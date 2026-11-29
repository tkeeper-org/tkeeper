# Build and features

TKeeper has two build-time selectors:

- `keeper.features`: command types, endpoints, ECIES, and seal providers
- `keeper.platforms`: cryptographic algorithms and protocols

A usable production artifact must include at least one platform.

## Build default production modules

```bash
./gradlew build -Pkeeper.features=all -Pkeeper.platforms=all
```

`build` runs unit tests across the project and produces a deployable jar through `shadowJar`.
Functional and performance tests run only when requested explicitly. `releaseGate` includes the functional suite.

To run only the root, SDK, and selected module unit tests:

```bash
./gradlew :build -Pkeeper.features.all=true -Pkeeper.platforms.all=true
```

The jar lands under:

```text
build/libs/tkeeper-4.2.0.jar
```

TKeeper requires Java 25.

Packaging checks the selected modules and required security components before the
Docker image is built. See [Build-time security](../security-model/build-time-security.md)
for artifact selection and deployment checks.

## Build a smaller artifact

To include EVM signing and ECIES:

```bash
./gradlew :build -Pkeeper.features=evm,ecies -Pkeeper.platforms=ecc
```

To include only ML-DSA:

```bash
./gradlew :build -Pkeeper.platforms=pqc
```

Use `evm` to include EVM transactions.
Use `digital-assets` for Bitcoin, EVM, Tron, XRP, Solana, and XLM, and `agentic-payments` for both AP2 and MC VI:

```bash
./gradlew :build -Pkeeper.features=agentic-payments,digital-assets -Pkeeper.platforms=ecc
```

## Select a native OS/CPU target

`keeper.platforms` selects cryptographic modules (`ecc` and `pqc`). The separate `target`
property selects native libraries packaged into the **production** fat jar. By default,
`target=all` keeps native binaries for every bundled OS/CPU combination and produces
`build/libs/tkeeper-4.2.0.jar`.

Build the complete feature set for a Linux amd64 host with a smaller jar:

```bash
./gradlew shadowJar -Pkeeper.features=all -Pkeeper.platforms=all -Ptarget=linux-amd64
```

The output is `build/libs/tkeeper-4.2.0-linux-amd64.jar`. To keep every bundled native variant, use
`-Ptarget=all` or omit `target`:

```bash
./gradlew shadowJar -Pkeeper.features=all -Pkeeper.platforms=all -Ptarget=all
```

| `target` | Output classifier |
| --- | --- |
| `all` (default) | none |
| `linux-amd64` | `linux-amd64` |
| `linux-arm64` | `linux-arm64` |
| `macos-amd64` | `macos-amd64` |
| `macos-aarch64` | `macos-aarch64` |
| `windows-amd64` | `windows-amd64` |

A targeted jar contains native libraries for the selected OS/CPU. Java classes and
features stay the same. Keeper checks the bundled native libraries during packaging
and verifies their integrity before loading them at startup.

System loading is turned off by default. On Linux arm64 and macOS amd64, no crypto
natives are bundled: install GMP, libsodium, and (for `ecc`) secp256k1, then explicitly
allow their use with `-Dkeeper.native.allow-system=true`. Set `-Djava.library.path`
to their directory if needed. RocksDB requires a compatible JNI library
when its embedded variant is unavailable. System libraries are trusted without digest
verification. Fallback is allowed only when the artifact has no bundled library for
the host's OS/CPU. If a bundled library is expected but missing, changed, unreadable, or
unloadable, startup fails even with the flag enabled. Unexpected native resources also
stop startup.

The production Dockerfile provides the system crypto libraries and sets the JVM
library path. A standalone jar does not install them. For the loading smoke task,
pass `-Pkeeper.native.allow-system=true` to forward the explicit opt-in to its JVM.
Linux targets use glibc binaries. For musl-based distributions, use `target=all` and
verify the remaining native dependencies. A targeted jar is specific to its OS/CPU.

`shadowJar` checks that the targeted archive contains the required runtime classes
and native libraries and excludes other targets. Run the loading check on the target
host as well. Archive validation cannot detect host library-loading failures.

On the target host, load the native libraries from the built jar with:

```bash
./gradlew smokeTargetJar -Pkeeper.features=all -Pkeeper.platforms=all -Ptarget=linux-amd64
```

This checks the JVM OS/CPU against `target`, then loads RocksDB, GMP, libsodium, and
secp256k1 when `ecc` is selected. It fails if a required library cannot load. For
Linux arm64 or macOS amd64, provide these system libraries in the JVM library path.
Set `JAVA_TOOL_OPTIONS=-Djava.library.path=/path/to/libs` for a standalone
run. A cross build needs this smoke command run on the target OS/CPU. It cannot validate
native loading on the build host.

Keeper rejects `--enable-native-access=ALL-UNNAMED` at startup.

## Feature and platform matrix

| Need | Feature selector | Platform selector |
| --- | --- | --- |
| EVM transaction authority | `evm` or `digital-assets` | `ecc` |
| Bitcoin transaction authority | `bitcoin` or `digital-assets` | `ecc` |
| Tron transaction authority | `tron` or `digital-assets` | `ecc` |
| XRP transaction authority | `xrp` or `digital-assets` | `ecc` |
| Solana transaction authority | `solana` or `digital-assets` | `ecc` |
| XLM and Soroban authority | `xlm` or `digital-assets` | `ecc` |
| AP2 payment authority | `ap2` or `agentic-payments` | `ecc` |
| MC VI payment authority | `mc-vi` or `agentic-payments` | `ecc` |
| X.509 certificate authority | `x509` | `ecc` |
| ECIES | `ecies` | `ecc` |
| Deferred operations authorized by a mandate | `mandate` (explicit opt-in, excluded from `all`) | any required crypto platform |
| Peer share recovery | `recovery` (explicit opt-in) | `ecc`, `pqc`, or both |
| AWS KMS seal provider | `seal-aws` | any required crypto platform |
| Google KMS seal provider | `seal-gcloud` | any required crypto platform |
| Developer token authentication | `auth-dev` (explicit opt-in, excluded from `all`) | any required crypto platform |
| Authority policy dry run | `dry-run` (explicit opt-in, excluded from `all`) | any required crypto platform |
| ML-DSA identities | none | `pqc` |
| Default production set | `all` | `all` |

Include the platform required by each selected feature and key algorithm.

Recovery is an explicit artifact capability. Selecting it adds the base recovery API and the
recovery module for each selected platform:

```bash
./gradlew :build -Pkeeper.features=recovery -Pkeeper.platforms=ecc
./gradlew :build -Pkeeper.features=recovery -Pkeeper.platforms=pqc
./gradlew :build -Pkeeper.features=recovery -Pkeeper.platforms=ecc,pqc
```

These commands build recovery for ECC, ML-DSA, or both. Select `recovery` once.
The selected platforms determine which recovery protocols are included. Recovery,
`auth-dev`, `dry-run`, and `mandate` are excluded from `keeper.features=all`.

Treat this as a maintenance artifact. After recovery, rebuild and redeploy the normal production
artifact without the `recovery` selector. Setting `keeper.recovery=false` alone leaves the recovery
code and routes in the artifact.

To include developer authentication, select `auth-dev` explicitly:

```bash
./gradlew :build -Pkeeper.features=auth-dev -Pkeeper.platforms=ecc
```

Build the dry-run endpoint explicitly in the same way:

```bash
./gradlew :build -Pkeeper.features=dry-run -Pkeeper.platforms=ecc
```

Use [TKeeper Hub](https://tkeeper.org/hub) to connect AI agents through MCP. Hub runs
separately from Keeper and uses its core [configuration and identity catalog APIs](../api-reference/configuration.md).

## Selection properties

| Scope | Features | Platforms |
| --- | --- | --- |
| Runtime jar | `keeper.features` | `keeper.platforms` |
| Docker build | `keeper.docker.features` | `keeper.docker.platforms` |
| Select all | `keeper.features.all=true` | `keeper.platforms.all=true` |

Comma-separated selectors accept short names such as `ecies`, `ecc`, and `pqc`. `all` selects every
default production module in that category. Explicit features such as `recovery`, `auth-dev`, `dry-run`, and `mandate` are
not included.

Feature aliases such as `feature-xlm` select the same module as `xlm`. Unknown feature or platform names
fail the build, including names passed through the Docker selectors.

`target` is independent of these selectors. Invalid target names fail the Gradle build
instead of silently producing a jar with mismatched native libraries.

## Docker

Build the production Docker image:

```bash
./gradlew dockerBuild -Pkeeper.features=all -Pkeeper.platforms=all
```

For a Linux amd64 or arm64 image, pass `-Ptarget=linux-amd64` or
`-Ptarget=linux-arm64`. The Docker build uses the matching `--platform` and the
matching production jar. `target=all` preserves the existing Docker build with the
multi-target native jar. macOS and Windows targets cannot be used with `dockerBuild` because the
Dockerfile produces Linux images.

`dockerBuild` also loads the jar's native libraries inside the target image before
finishing. For `linux-arm64` on an amd64 host, Docker must be able to execute arm64
build steps (such as an arm64 builder or emulation).

Docker builds reject a JAR with the wrong build profile or SHA-256. Use the Gradle
Docker tasks to supply the matching artifact and checksum.

Images default to refusing system fallback too. Linux arm64 images need an explicit
opt-in for their system crypto libraries:

```bash
./gradlew dockerBuild -Pkeeper.platforms=ecc -Ptarget=linux-arm64 -Pkeeper.native.allow-system=true
```

This passes `TKEEPER_ALLOW_SYSTEM_LIBRARIES=true` to the Docker build and records
`-Dkeeper.native.allow-system=true` in the image's default JVM options. Protect the
image and its system libraries as trusted deployment inputs.

Build a recovery image for both ECC and ML-DSA:

```bash
./gradlew dockerBuild \
  -Pkeeper.docker.features=recovery \
  -Pkeeper.docker.platforms=ecc,pqc
```

Production image tags:

```text
exploit/tkeeper:4.2.0
exploit/tkeeper:latest
```

The production image enables JNI and FFM access for the `org.exploit.tkeeper.nativeaccess`
module and denies native access to the classpath. The service runs as UID 185 with
root-owned JARs and JVM options. The launcher disables Base64 acceleration as a
mitigation for CVE-2026-114938. Startup rejects JVM options that restore native
access to the classpath or re-enable Base64 acceleration.

The production image uses a Red Hat OpenJDK runtime linked without Java
instrumentation, Attach, or JDWP. The launcher also disables loading agents into
the running JVM. Adding `-javaagent` prevents JVM startup.

The production launcher accepts the following JVM options in `JAVA_TOOL_OPTIONS`,
`JDK_JAVA_OPTIONS`, `JAVA_OPTS_APPEND`, `JAVA_OPTS`, and `_JAVA_OPTIONS`:

| Purpose | Allowed options |
| --- | --- |
| Heap and stack sizes | `-Xms`, `-Xmx`, `-Xss` followed by an integer number of bytes or a `k`, `m`, or `g` size such as `-Xmx2g` |
| Heap as a percentage of memory | `-XX:InitialRAMPercentage=`, `-XX:MinRAMPercentage=`, `-XX:MaxRAMPercentage=` followed by a number such as `65.5` |
| Available CPU count | `-XX:ActiveProcessorCount=` followed by a positive integer |
| JVM logging | `-Xlog` with `gc` or `safepoint` tags. Select tag combinations and levels, and send logs with optional decorations to `stdout` or `stderr`. |

Separate options with spaces, tabs, or newlines. Use plain option tokens like
`-Xmx2g -Xlog:gc*:stderr`. The launcher passes options in the listed variable
order. If the same size, percentage, or CPU option appears more than once, the
last value takes effect. `JAVA_MAX_MEM_RATIO` supplies the default maximum heap
percentage before these options.

The launcher rejects any option outside this list before starting Java. This
includes agent flags, JVM argument files, file log outputs, and system properties.
Container command arguments are also rejected. Set TKeeper options in
`application.conf` or use the corresponding environment variables. For JVM TLS trust, set
`KEEPER_JAVA_TRUST_STORE` and, if needed, `KEEPER_JAVA_TRUST_STORE_TYPE` and
`KEEPER_JAVA_TRUST_STORE_PASSWORD`. To add JVM security properties, set
`KEEPER_JAVA_SECURITY_PROPERTIES` to an absolute path inside the container.

Run the image:

```bash
docker run --rm \
  -p 8080:8080 \
  -p 9090:9090 \
  -v "$PWD/config:/etc/tkeeper:ro" \
  -v "$PWD/data:/var/lib/tkeeper" \
  -e KEEPER_CONFIG_LOCATION=/etc/tkeeper \
  exploit/tkeeper:4.2.0
```

## Test images

`exploit/tkeeper:dev` and `exploit/tkeeper:production-it` are test images. The development
image includes controls that can corrupt keys and protocol state. Deploy the production
image or JAR for normal service.

Run `./gradlew releaseGate` before publishing a source build. It builds the test images and
runs module tests, artifact checks, and the functional suite. See
[Integration tests](../operations/integration-tests.md) for requirements and focused checks.

## Common failures

### Feature endpoint returns 404

The feature was not included in the artifact.

Rebuild with the required feature and platform.

For recovery, select the base feature and the required platforms:

```bash
./gradlew :build -Pkeeper.features=recovery -Pkeeper.platforms=ecc,pqc
```

### No provider for algorithm

The platform was not included in the artifact.

Rebuild with the required platform:

```bash
./gradlew :build -Pkeeper.features=evm -Pkeeper.platforms=ecc
```
