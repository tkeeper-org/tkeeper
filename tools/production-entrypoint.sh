#!/bin/sh
set -efu
unset IFS

reject() {
  printf '%s\n' "$1" >&2
  exit 1
}

allowed_jvm_option() {
  case "$1" in
    -Xms*|-Xmx*|-Xss*)
      printf '%s\n' "$1" | LC_ALL=C /usr/bin/grep -Eq '^-X(ms|mx|ss)[0-9]+[kKmMgG]?$'
      ;;
    -XX:ActiveProcessorCount=*)
      printf '%s\n' "${1#*=}" | LC_ALL=C /usr/bin/grep -Eq '^[1-9][0-9]*$'
      ;;
    -XX:InitialRAMPercentage=*|-XX:MinRAMPercentage=*|-XX:MaxRAMPercentage=*)
      printf '%s\n' "${1#*=}" | LC_ALL=C /usr/bin/grep -Eq '^[0-9]+([.][0-9]+)?$'
      ;;
    -Xlog:*)
      log_selector='(gc|safepoint)([+][a-z]+)*[*]?(=(trace|debug|info|warning|error|off))?'
      printf '%s\n' "${1#-Xlog:}" | LC_ALL=C /usr/bin/grep -Eq "^${log_selector}(,${log_selector})*(:(stdout|stderr)?(:[a-z,]+)?)?$"
      ;;
    *) return 1 ;;
  esac
}

[ "$#" -eq 0 ] || reject 'Production JVM does not accept container command arguments'

set -- "-XX:MaxRAMPercentage=${JAVA_MAX_MEM_RATIO:-75}"

for source in \
  "JAVA_TOOL_OPTIONS=${JAVA_TOOL_OPTIONS:-}" \
  "JDK_JAVA_OPTIONS=${JDK_JAVA_OPTIONS:-}" \
  "JAVA_OPTS_APPEND=${JAVA_OPTS_APPEND:-}" \
  "JAVA_OPTS=${JAVA_OPTS:-}" \
  "_JAVA_OPTIONS=${_JAVA_OPTIONS:-}"; do
  for option in ${source#*=}; do
    allowed_jvm_option "$option" || reject "Unsupported production JVM option in ${source%%=*}"
    set -- "$@" "$option"
  done
done

unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS JAVA_OPTS_APPEND JAVA_OPTS _JAVA_OPTIONS

if [ -n "${KEEPER_JAVA_SECURITY_PROPERTIES:-}" ]; then
  case "$KEEPER_JAVA_SECURITY_PROPERTIES" in
    //*|[!/]*) reject 'KEEPER_JAVA_SECURITY_PROPERTIES must be an absolute file path' ;;
  esac

  [ -r "$KEEPER_JAVA_SECURITY_PROPERTIES" ] || reject 'Cannot read KEEPER_JAVA_SECURITY_PROPERTIES'
  set -- "$@" "-Djava.security.properties=file:$KEEPER_JAVA_SECURITY_PROPERTIES"
fi

if [ -n "${KEEPER_JAVA_TRUST_STORE:-}" ]; then
  set -- "$@" "-Djavax.net.ssl.trustStore=$KEEPER_JAVA_TRUST_STORE"
  set -- "$@" "-Djavax.net.ssl.trustStoreType=${KEEPER_JAVA_TRUST_STORE_TYPE:-PKCS12}"
  set -- "$@" "-Djavax.net.ssl.trustStorePassword=${KEEPER_JAVA_TRUST_STORE_PASSWORD:-}"
fi

exec /opt/tkeeper-java/bin/java \
  @/deployments/production-java.options \
  @/deployments/native-library.options \
  "$@" -jar /deployments/tkeeper.jar
