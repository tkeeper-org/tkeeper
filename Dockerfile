FROM registry.access.redhat.com/ubi9/openjdk-25:1.24 AS java-base
USER 0

FROM java-base AS java-build

ARG TKEEPER_JAR=build/docker/production/tkeeper.jar
ARG TKEEPER_PROFILE=production
ARG TKEEPER_JAR_SHA256

WORKDIR /tmp

COPY ${TKEEPER_JAR} ./tkeeper.jar
COPY tools/verify-docker-jar.sh tools/DockerNativeModule.java tools/NativeJarSmoke.java ./

RUN case "${TKEEPER_PROFILE}" in production|production-test) ;; *) echo "Unsupported production Docker profile" >&2; exit 1 ;; esac \
 && sh verify-docker-jar.sh /tmp/tkeeper.jar "${TKEEPER_PROFILE}" "${TKEEPER_JAR_SHA256}" \
 && java DockerNativeModule.java tkeeper.jar tkeeper-native.jar \
 && chmod 0444 tkeeper.jar tkeeper-native.jar \
 && javac -d /tmp NativeJarSmoke.java

FROM java-base AS java-runtime

RUN jvm_version=$(rpm -q --qf '%{VERSION}-%{RELEASE}' java-25-openjdk-devel) \
 && microdnf install -y --setopt=install_weak_deps=0 "java-25-openjdk-jmods-${jvm_version}" binutils \
 && jlink --add-modules java.desktop,java.naming,java.net.http,java.security.jgss,java.sql,jdk.crypto.ec,jdk.crypto.cryptoki,jdk.localedata,jdk.management,jdk.net,jdk.unsupported,jdk.zipfs \
      --no-header-files --no-man-pages --output /opt/tkeeper-java \
 && find /opt/tkeeper-java -name '*.so' -type f -exec strip --strip-debug {} + \
 && cp -aL "$JAVA_HOME/conf/." /opt/tkeeper-java/conf/ \
 && ln -sf /etc/pki/java/cacerts /opt/tkeeper-java/lib/security/cacerts \
 && microdnf clean all

FROM registry.access.redhat.com/ubi9/ubi:9.7

ARG TKEEPER_VERSION=dev
ARG TKEEPER_TARGET=all

LABEL maintainer="TKeeper Labs" \
      app.name="tkeeper" \
      org.opencontainers.image.title="tkeeper" \
      org.opencontainers.image.version="${TKEEPER_VERSION}"

ENV JAVA_HOME=/opt/tkeeper-java
ENV PATH="/opt/tkeeper-java/bin:${PATH}"

RUN dnf install -y --setopt=install_weak_deps=False ca-certificates crypto-policies nss \
 && dnf clean all

COPY --from=java-runtime /opt/tkeeper-java /opt/tkeeper-java
COPY --from=java-runtime /usr/lib64/java-25-openjdk/libnssadapter.so /usr/lib64/java-25-openjdk/
COPY --from=java-build /tmp/tkeeper.jar /tmp/tkeeper-native.jar /deployments/
COPY --from=java-build /tmp/NativeJarSmoke.class /tmp/NativeJarSmoke.class
COPY tools/production-java.options /deployments/production-java.options
COPY tools/production-entrypoint.sh /usr/local/bin/tkeeper-run

RUN java \
      @/deployments/production-java.options \
      -cp /deployments/tkeeper.jar:/tmp \
      NativeJarSmoke "${TKEEPER_TARGET}" container \
 && chown root:root /deployments \
 && chmod 0755 /deployments \
 && chmod 0555 /usr/local/bin/tkeeper-run \
 && chmod 0444 /deployments/*.options \
 && useradd --uid 185 --gid 0 --create-home --home-dir /home/default --shell /sbin/nologin --no-log-init default \
 && chmod 0770 /home/default \
 && install -d -o 185 -g 0 -m 0775 /deployments/data \
 && rm /tmp/NativeJarSmoke.class

WORKDIR /deployments

USER 185

EXPOSE 8080 9090

ENTRYPOINT ["/usr/local/bin/tkeeper-run"]
