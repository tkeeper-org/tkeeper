# Integration tests

The integration suites run against multi-node TKeeper clusters managed by Testcontainers. Most functional tests use Docker Compose. Production transport tests use an isolated generated-TLS topology.

## Requirements

- Java 25
- Docker Engine
- `docker-compose` or `docker compose`
- Colima on macOS; the Gradle harness configures its Docker socket

## Run suites

Run the complete release verification, including all module tests, artifact isolation, test-container builds, and functional tests:

```bash
./gradlew releaseGate
```

Performance benchmarks are intentionally excluded from `releaseGate`.

Build both required images from the repository root:

```bash
./gradlew buildTestContainers
```

This builds:

- `exploit/tkeeper:dev` contains default and explicit features, both recovery platform modules,
  and failure injection for the Compose suites;
- `exploit/tkeeper:production-it` uses the production UBI Dockerfile and a production-only ECC jar for transport security tests.

Run all functional tests:

```bash
./gradlew :integration-tests:functional:test
```

Functional tests do not rebuild the images. Re-run `buildTestContainers` after changing app code, dependencies, or Dockerfiles. Repeated and filtered test runs reuse the current images but always execute when requested.

Run one class with:

```bash
./gradlew :integration-tests:functional:test \
  --tests 'org.exploit.test.functional.SignatureTests'
```

Performance tests are separate and do not use the automatic functional-suite image build:

```bash
./gradlew :integration-tests:performance:test
```

Do not pass `keeper.features` or `keeper.platforms`. The dedicated integration classpath always includes:

- every default production feature
- the explicit opt-in `:features:auth-dev`, `:features:dry-run`, `:features:mandate`, and `:features:recovery` modules
- both recovery platform modules
- `platform-ecc` and `platform-pqc`
- the test-only `:integration-tests:failure-injection` module

Regular `shadowJar` and `dockerBuild` artifacts do not include failure injection. Dry run and recovery
are included only when explicitly selected. Never deploy the integration image as a production runtime.

Verify that the artifact used for production transport tests excludes `auth-dev`, `dry-run`, recovery, and
failure injection while the integration artifact contains all four:

```bash
./gradlew artifactIsolationTest
```

This also verifies that bundled Jackson, Bouncy Castle, Guava, Yubico, CBOR, HTTP client,
and SLF4J classes match their resolved runtime dependencies. It rejects conflicting
copies hidden inside shaded module jars. The production `shadowJar` applies the same check.

The functional suite is split by boundary:

| Class | Coverage |
| --- | --- |
| `SignatureTests` | ECC and ML-DSA signing and verification |
| `KeyLifecycleTests` | create, refresh, rotate, and PQC-specific lifecycle behavior |
| `AuthorityPolicyTests` | typed authority materialization and policy decisions |
| `SshAuthorityTests` | OpenSSH user certificates issued by threshold and mono P-256 and Ed25519 keys, `sshd` logins with a forced command, expiry, single-run host guard, CA key rotation, policy and format rejections |
| `SshCertificateSubjectTests` | OpenSSH certificates only for the authenticated caller, on every coordinator and under a mandate |
| `DryRunTests` | opt-in policy evaluation, authentication, and fail-closed request validation |
| `FailureInjectionTests` | corruption, malicious signing packages, transcript mutations, ECC/PQC DKG and FROST/GG20/ML-DSA protocol-order violations, sequential replay, eight-way transition races, in-flight protocol restarts, demotion, and consistency repair |
| `RecoveryFailureInjectionTests` | production-TLS 3-of-5 ECC/PQC recovery, two differently damaged peers, explicit healthy helpers, mode restarts, full historical state and Approvers rebuild, WebAuthn runtime/certificates, destroyed generations, transaction rollback, prefix isolation, and post-recovery signing |
| `ProductionTransportSecurityTests` | generated PKI, public HTTPS/JWT, HTTPS JWKS rotation, internal mTLS/SPKI, and fail-closed startup variants |
| `JwtPermissionClaimsTests` | production-image Cognito-style JWT audience from `client_id`, permissions from roles, JSON Pointer and prefixed group claims, namespace filtering, token and local deny, invalid patterns, required claims, resolved identity, and startup rejection |
| `QuorumPromotionTests` | mono-to-threshold promotion |
| `KeyImportTests` | trusted-dealer import |
| `FourEyeControlTests` | approval binding and replay rejection |
| `ApproversTests` | core registry over HTTPS/JWT, independent permissions, normalized versions, metadata revisions, races across nodes, filtering, pagination, replication to every peer, and restart persistence |
| `ApproverReferenceTests` | pinned key and authority refs, cumulative groups, method substitution, missing descriptors on a follower, duplicate keys across representations, 1-of-n policies, and lifecycle replacement under old approvals |
| `IdentityCatalogTests` | signing-permission filtering without inventory access, pagination, attached authority command schemas, invalid query input, authentication, cache headers, and sealed access |
| `KeeperConfigurationTests` | authenticated configuration without permissions, sealed access, current quorum, authority types and seal provider, core module identity in the production artifact |
| `ApprovalExpirationTests` | seconds-based deadlines, stable repeated preparation, insufficient and accepted proofs, expired windows without renewal |
| `WebAuthnApproversTests` | JWT and invitation required on finish, independent registrar and recipient, invitation scope and context substitution, invalid tokens and ceremonies, competing credential races, session quotas, durable consumption after peer/writer restart |
| `ApproverProtocolFailureTests` | independent follower permissions and enrollment command restrictions against a forged writer, real challenge expiry, complete confirmation delivered by survivors after writer failure and restart, signing/read/health progress while peer PREPARE is held |
| `ApproverPromotionTests` | mono registry and active WebAuthn sessions transferred without key sets, future targets offline during mono registration, promotion permissions, restored ownership indexes, and threshold mutations |
| `FourEyeWebAuthnTests` | ES256 assertions, mixed quorum, method isolation, peer verification, nonce races, and lifecycle policies |
| `PgpSealInitTests` | Shamir shares encrypted to PGP keys at init: key-count, duplicate and invalid-key rejection without initialization, GnuPG 2.2 decryption and unseal on `keeper-9` |
| `SealManagerTests` | seal and unseal providers |

See the [functional test sources](functional/src/test/kotlin/org/exploit/test/functional/) for the complete set.

Run only the share-recovery scenario:

```bash
./gradlew :integration-tests:functional:test \
  --tests 'org.exploit.test.functional.RecoveryFailureInjectionTests'
```

The corrupted-share Schnorr and ECDSA scenarios make up to ten signing attempts because a 2-of-3 coordinator may select the peer whose share is intact. Assuming independent 50/50 peer selection, there is still about a 0.1% chance that the corrupted peer is never selected and either test fails. Stable latency bias can make the actual probability higher.

See [Focused test scenarios](SCENARIOS.md) for filtered protocol, registry, restart, and fuzzing commands.

## Test topology

- client index `3` targets a peer with coordinator endpoints turned off
- client index `2` targets a peer using the HSM seal provider
- test execution is single-fork and JUnit parallel execution is turned off

When diagnosing a cluster failure, use the prefixed `keeper-1`, `keeper-2`, and `keeper-3` logs to identify the peer and protocol stage that failed.

## Production transport coverage

`ProductionTransportSecurityTests` starts a separate three-node topology from the production UBI image and a jar that excludes development authentication and failure injection. The fixture generates an ephemeral CA, per-peer PKCS12 identities, trust stores, JWT signing keys, and an HTTPS JWKS endpoint for every run. The fixture creates private test credentials for each run.

The topology exercises:

- public HTTP/2 over TLS 1.2 and 1.3, rejection of plaintext, wrong CAs, and wrong hostnames;
- JWT claim, signature, algorithm, subject, audience, permission, and development-token negatives;
- HTTPS JWKS rotation, old-key revocation, and last-known-good retention on every peer;
- internal mTLS client-certificate presence, CA, EKU, signed peer authentication, and distinct SPKI bindings;
- outbound peer TLS CA and hostname validation through the real keeper Jetty client;
- threshold DKG/sign/verify, peer restart, and recovery after TLS or pin failures;
- PEM hot rotation with continuous new connections and a deliberately mismatched cert/key interval;
- fail-closed startup for unsafe TLS, peer URL, JWKS/OIDC URL, and SPKI configurations.

The migration suites also verify V1 transaction logging, readiness/sealed behavior, audit continuity, persistence across container restart, and rejection of synthetic migration roots.

Run only this class with:

```bash
./gradlew :integration-tests:functional:test \
  --tests 'org.exploit.test.functional.ProductionTransportSecurityTests'
```

## macOS

The current Gradle harness expects Colima. Use Colima 0.10+ with its gRPC port forwarder:

```bash
colima start --port-forwarder grpc
```

Gradle uses `COLIMA_SOCKET_ENV` when set, otherwise `~/.colima/default/docker.sock`, and routes published Testcontainers ports through `127.0.0.1`. Set `TESTCONTAINERS_HOST_OVERRIDE` explicitly only when using a different reachable host.
