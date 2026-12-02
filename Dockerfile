FROM registry.access.redhat.com/ubi9/openjdk-25:1.24@sha256:b5480cc1e20a49b9d34b9a65f9c2af408cf880ecf945b0a0f598f9c03b20711a AS java-base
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

FROM registry.access.redhat.com/ubi9/ubi:9.9@sha256:7e9e550cff08de263c70e4808b5d93d3cc9efd371e23e5ef2700919896696609

ARG TKEEPER_VERSION=dev
ARG TKEEPER_RELEASE=1
ARG TKEEPER_REVISION=unknown
ARG TKEEPER_IMAGE=tkeeper
ARG TKEEPER_TITLE="TKeeper"
ARG TKEEPER_SUMMARY="TKeeper keeper peer"
ARG TKEEPER_DESCRIPTION="TKeeper keeper peer: policy-governed threshold signing for AI agents, services and other non-human identities."
ARG TKEEPER_TARGET=all

LABEL name="tkeeper/${TKEEPER_IMAGE}" \
      vendor="TKeeper Labs" \
      maintainer="TKeeper Labs" \
      version="${TKEEPER_VERSION}" \
      release="${TKEEPER_RELEASE}" \
      summary="${TKEEPER_SUMMARY}" \
      description="${TKEEPER_DESCRIPTION}" \
      io.k8s.display-name="${TKEEPER_TITLE}" \
      io.k8s.description="${TKEEPER_DESCRIPTION}" \
      io.openshift.tags="tkeeper,threshold-signing,mpc,keeper" \
      url="https://github.com/tkeeper-org/tkeeper" \
      vcs-ref="${TKEEPER_REVISION}" \
      org.opencontainers.image.title="${TKEEPER_IMAGE}" \
      org.opencontainers.image.description="${TKEEPER_SUMMARY}" \
      org.opencontainers.image.vendor="TKeeper Labs" \
      org.opencontainers.image.version="${TKEEPER_VERSION}" \
      org.opencontainers.image.revision="${TKEEPER_REVISION}" \
      org.opencontainers.image.source="https://github.com/tkeeper-org/tkeeper" \
      org.opencontainers.image.licenses="Apache-2.0"

COPY LICENSE.md /licenses/LICENSE.md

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
