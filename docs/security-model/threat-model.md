# Threat model

TKeeper protects key material and controls how keys can be used. It also provides signatures and proofs that external systems can use to authorize actions.

For concrete authorities, TKeeper parses the command and checks policy, approvals, audit, and key state before signing. The receiving system must verify the signature and execute the exact signed action. Raw `arbitrary` signing has no intent policy.

TKeeper uses Anvil for its cryptographic protocols and arithmetic. The Anvil threat model describes FROST, GG20, threshold ML-DSA, and Paillier. [Anvil threat model](https://github.com/exploit-org/anvil/blob/main/THREAT_MODEL.md)

## Scope

In scope:

- client authentication and authorization
- authority policy
- four-eye approvals and peer-side replay protection
- peer authentication and Byzantine behavior
- seal and unseal
- local key share storage
- key lifecycle operations
- trusted dealer import
- audit log integrity and sink enforcement
- external control-plane client access
- shared random generator, configured entropy inputs, and failure behavior
- timing protections for specific cryptographic operations
- accidental misuse of protected APIs or production build profiles
- integrity and source selection of GMP, libsodium, secp256k1, and RocksDB JNI at app startup

Out of scope:

- compromise of at least `threshold` peers
- downstream systems that execute effects without verifying TKeeper proof
- bad authority policies approved by operators
- physical side channels
- microarchitectural attacks from a process sharing the host
- malicious changes to build inputs or build infrastructure
- host hardening
- compromise of the OS or container runtime inside the Keeper execution environment
- host or hypervisor compromise beyond the memory isolation provided by a deployment TEE
- bugs inside cloud KMS, HSM firmware, or external identity providers

## Assumptions

In threshold mode, each peer stores a local key share and an operation requires a quorum. In mono mode, one peer stores the full private key. Compromise inside that peer's execution environment exposes the key.

Compromising fewer than `threshold` peers must not give the attacker a usable private key. Compromising at least `threshold` peers breaks the threshold model.

The keeper must be unsealed before it can run a protected operation.

Production artifacts include only explicitly selected platforms and features. The dedicated integration artifact contains failure-injection controls and must not be deployed as a production image.

The build, dependencies, and delivered artifact are trusted inputs. Operators who enable `-Dkeeper.native.allow-system=true` also trust the selected system libraries, their dependencies, and the loader search paths.

Authorities are part of the signing boundary. A key either uses `arbitrary` for raw signing or uses concrete authority policies. `arbitrary` cannot be mixed with concrete authorities on the same key.

Concrete authorities use digest-pinned OCI references. A tag is mutable and does not identify a fixed policy artifact.

Audit events are signed with the integrity key. When audit is enabled, at least one configured sink must accept the event.

## Assets

| Asset | Confidentiality | Integrity | Availability |
| --- | --- | --- | --- |
| Local key shares | Critical | Critical | High |
| DEK | Critical | Critical | High |
| KEK or unseal material | Critical | Critical | High |
| Shamir unseal shares | Critical | Critical | High |
| HSM or cloud KMS credentials | Critical | Critical | High |
| JWT signing keys and the published JSON Web Key Set | High | Critical | High |
| Key metadata and authorities | Low | Critical | High |
| Public keys and commitments | Public | Critical | High |
| Authority OCI artifacts | Low | Critical | High |
| Keys for four-eye approvals | High | Critical | Medium |
| Audit records | Low | Critical | High |
| Session context | Low | Critical | High |
| Entropy inputs and random generator state | Critical | Critical | High |
| Build profiles and access rules | Low | Critical | High |
| Native crypto and RocksDB implementations | Low | Critical | High |

## Trust boundaries

Client to Keeper:

Requests are untrusted until authenticated and authorized. JWT mode validates token signature, `kid`, audience, configured issuer, token lifetime, and subject. JWT mode also requires TLS on the public server so bearer credentials are not accepted over plaintext. Dev token mode is for controlled environments.

Keeper to Keeper:

Protected internal routes require TLS outside dev mode. Requests and authenticated responses are signed and bound to the claimed peer id, request nonce, request hash, status, and body. Configure mTLS with a distinct SPKI pin per peer to bind that claimed id to the transport certificate. Without it, first enrollment depends on the shared bootstrap token and network path. Actor credentials are forwarded only to internal operation entrypoints that enforce their permissions. Peers reject invalid signing contributions. Protocols report an imposter only for failures attributable to a sender. Normal ML-DSA rejection sampling can fail without such attribution.

Keeper to OCI registry:

Authorities are loaded only from explicitly allowed OCI registries. Digest-pinned references protect against tag drift. Keeper validates each document's authority id and stores it with the reference in key metadata. Documents with duplicate ids cannot be attached to one key.

Keeper to seal provider:

Seal providers protect the DEK. Built-in providers are Shamir and HSM. External providers are AWS and Google KMS features.

Keeper to deployment host:

TKeeper can run on premises in a trusted execution environment (TEE), including a confidential VM using AMD SEV-SNP or Intel TDX. The TEE isolates private memory used by the JVM and native cryptography from the host and hypervisor. Before unsealing, verify the VM attestation and confirm that debug access is off. [AMD SEV-SNP](https://www.amd.com/en/developer/sev.html) and [Intel TDX architecture](https://cdrdv2-public.intel.com/865787/intel-tdx-module-base-spec-348549007.pdf)

Keeper storage:

Stored key material uses authenticated encryption. Signed records bind their payload to a column family and record ID. Encrypted integrity private keys and audit HMAC keys bind to their exact record IDs. These bindings protect records against relocation.

Keeper validates existing state before committing a storage migration. Operations remain unavailable during migration. If validation fails, the peer remains sealed, including during auto-unseal. Refresh or rotation writes a signed generation that binds the key material to its storage location. [Local storage tampering](#t-9-local-storage-read-or-tamper)

The signed initialization envelope binds the peer id and quorum tuple after unseal. Integrity and HMAC version pointers are checked against the latest stored version. Integrity-key rotation retains historical public keys but removes historical private keys.

Browser to control-plane client:

Keeper does not serve a bundled UI. A separately hosted browser client calls the authenticated
public APIs. Its operator controls browser session handling and content security headers.

Entropy providers to Keeper:

Keeper receives processed output from the strong random provider configured in the JVM and from PKCS#11 when HSM entropy is configured. HSM entropy can be used with Shamir sealing. Each provider is responsible for the health of its entropy source. [Randomness threats](#t-19-weak-or-unavailable-randomness)

Build to production artifact:

The selected profile determines the modules and security components in the artifact. The build checks calls to protected APIs against their declared owners. Services check identity, permissions, policy, approvals, and key state when admitting a request. [Build-time security](build-time-security.md)

Build to native execution:

The build selects native resources for the artifact profile and OS/CPU target. Their SHA-256 digests are compiled into the bootstrap and checked against the final JAR. Startup extracts those resources into fresh temporary directories, then verifies their hashes before loading them. Startup cannot substitute an unchecked system library for an expected bundled library.

System fallback is off by default in production. Fallback is allowed only when no expected embedded variant exists and no unlisted matching resource is present. A present expected digest makes resource, extraction, verification, and native linking errors fatal.

Test-image builds enable system fallback by default only for `linux/arm64`, which lacks bundled crypto natives. Other platforms keep system fallback turned off unless explicitly overridden. These images must not be deployed in production.

## Threats

### T-1: client impersonation

Attack:

An attacker uses a forged or stolen token to call signing, lifecycle, or inventory APIs.

Mitigation:

- Keeper selects a public key by `kid` from the JSON Web Key Set and verifies the JWT signature.
- Audience, configured issuer, lifetime, and subject are checked.
- Permissions are enforced per operation.
- Key operations use key-scoped permissions such as `tkeeper.key.<keyId>.sign`.

Residual risk:

A compromised IdP or long-lived token gives the attacker the permissions inside that token until it expires or is revoked.

### T-2: permission misconfiguration

Attack:

A principal gets broad permissions and uses a key or lifecycle operation outside its intended scope.

Mitigation:

- Permissions are explicit.
- Key operations can be scoped per key.
- Deny entries can restrict broad grants.
- Destructive operations use separate permissions.

Residual risk:

An operator can still grant broad access. Review wildcard grants before production use.

### T-3: authority downgrade

Attack:

An attacker tries to create or import a key with `arbitrary` authority and concrete authorities together, or tries to move a key from typed policy to raw signing.

Mitigation:

- `arbitrary` must be the only authority on a key.
- Keeper rejects refresh or rotation to `arbitrary` when the active generation has a concrete authority. The check uses the active generation metadata and also applies when Keeper promotes a pending generation.
- Concrete authorities require OCI references.
- Authority ids are validated.
- Authority policy is evaluated before signing starts.
- Asset Inventory exposes key authorities for review and export.

Residual risk:

An authorized operator can create a raw-signing key on purpose. Treat `arbitrary` keys as high risk.

### T-4: authority artifact tampering

Attack:

An attacker changes the authority artifact in the registry or points a key at a different policy.

Mitigation:

- Production references use `@sha256:...`.
- `oras.allowed-registries` restricts outbound pulls to exact registry authorities.
- TKeeper verifies the loaded authority id against the configured id.
- Authority metadata is part of signed key state.
- Audit logs record authority-related operations.

Residual risk:

If a bad policy is approved and pushed under its digest, TKeeper enforces that bad policy. Review authority artifacts before attaching them to keys.

### T-5: policy or intent modeling gap

Attack:

The policy sees a weak model of the requested action and allows a command whose real effect is unsafe.

Mitigation:

- Typed authorities validate command fields before policy evaluation.
- EVM, Bitcoin, X.509, and custom authorities have separate intent builders.
- `arbitrary` is isolated from typed authority keys.

Residual risk:

Policy can only enforce the effects it can model. Raw bytes give policy almost no semantic context. Custom authorities reject undeclared JSON fields. A backend can still bypass policy if it executes fields added after signing or taken from a separate request.

### T-6: four eye replay or bypass

Attack:

An attacker submits the same approved request or protocol attempt twice. The attacker can also copy proofs to another operation or try to count the same approver twice.

Mitigation:

- Approver proofs bind to the operation hash, including the coordinator ID, nonce, and timestamp.
- Duplicate approver keys are rejected.
- The coordinator consumes the nonce after all required proofs have verified and retains it across restarts for `keeper.nonce-ttl`.
- After verifying the coordinator identity, proofs, and operation binding, each participating follower consumes the protocol attempt ID in its admission transaction. The follower retains that record across restarts. A retry needs a fresh ID and must fit within the original approval deadline and the follower's `keeper.approval.max-attempts` limit of 12 by default.
- `m` must be at least `1`, and `m` cannot exceed `n`. A threshold of `1` authorizes any configured approver.

Residual risk:

Compromised approver keys can approve malicious requests. Store approver keys separately from TKeeper peers. A compromised coordinator can use fresh attempt IDs for the same approved request while the approval is valid and participating followers have budget left. A different quorum may include followers with unused budget.

### T-7: byzantine peer during signing

Attack:

A peer sends invalid FROST, GG20, or threshold ML-DSA data to corrupt a signature or bias the result.

Mitigation:

- FROST verifies peer proof material and signing contributions.
- FROST signing nonces are atomically consumed and cannot produce a second partial signature.
- GG20 verifies the ZK proof flow used by the protocol. MtA responses contain only the ciphertext and proof. The respondent mask and encryption randomness remain private.
- GG20 signing state emits at most one partial signature.
- FROST and GG20 session clients are destroyed on success, failure, expiry, and shutdown.
- Threshold ML-DSA binds commitments, reveals, participants, message context, and partial responses, then verifies the combined standard ML-DSA signature.
- Identified bad peers are returned as `imposters`.
- Signing restarts with fresh session state where the protocol reports an imposter.

Residual risk:

Byzantine peers can interrupt sessions and make signing unavailable. Threshold ML-DSA cannot identify the responsible peer for every failure. A defect that exposes an MtA mask or permits reuse of FROST/GG20 signing state can invalidate the threshold confidentiality assumption. Affected key generations require rotation, not refresh.

### T-8: policy downgrade during a key lifecycle operation

An operator with rotation or refresh permissions can try to replace a key's authority or policy with a more permissive one.

Keeper rejects rotation or refresh from a concrete authority to `arbitrary`. Set the key's four-eye mode to `LENIENT` to require approval for rotation and refresh, including changes to the key's authorities. Keeper checks approvals against the current generation's policy. The approvals bind to the proposed authorities and policy. [Four-eye control](four-eye-control.md)

Approvers can still authorize a weaker policy. Review the proposed authorities and policy before approving the operation.

### T-9: local storage read or tamper

Attack:

An attacker reads RocksDB files or changes stored records.

Mitigation:

- Key shares are encrypted at rest.
- The DEK is wrapped by seal material.
- Signed records protect integrity-sensitive state.
- A sealed keeper refuses protected operations.

Residual risk:

A host memory dump can expose runtime secrets on an unsealed peer running outside a TEE. In a confidential VM, host dumps cannot read the peer's private memory. Dumps taken inside the guest and plaintext data exported outside the TEE can still expose secrets. [Deployment trust boundary](#trust-boundaries)

Signatures detect altered or relocated records, but they cannot by themselves detect a coherent same-location replay of an older record set. This includes replaying a key head with its matching key and metadata records, or rolling back the complete database.

For stored generations without a location-bound signature, Keeper can authenticate the ciphertext and verify signed metadata independently. Those checks cannot detect prior substitution of a different valid ciphertext under the same DEK. Migration preserves that limitation. Refresh or rotation writes a signed generation with the location binding.

Keeper can read platform side-state and destroy markers whose stored format lacks an identity binding. Moving such a record can make the key unavailable when a consistency check fails.

Verify the database and backups before migrating storage. Deployments that require rollback detection need an independently protected monotonic checkpoint. Host storage controls, encrypted swap, and external audit export protect the surrounding storage and evidence.

### T-10: unseal material compromise

Attack:

An attacker obtains enough Shamir shares, HSM access, or cloud KMS rights to unwrap the DEK.

Mitigation:

- Shamir uses configurable `threshold` and `total`.
- HSM keeps wrapping keys outside TKeeper storage.
- AWS and Google KMS providers rely on provider IAM and KMS audit logs.
- Auto-unseal can be turned off.

Residual risk:

Seal providers move trust into operators, HSM policy, or cloud IAM. Treat that material like root recovery access.

### T-11: audit tampering or sink failure

Attack:

An attacker edits audit logs or makes sinks unavailable.

Mitigation:

- Audit events are signed with the integrity key, using Ed25519 when `ecc` is included, or ML-DSA-44 in a PQC-only build.
- Verification uses the integrity public key version recorded in the event.
- If audit is enabled, protected operations require at least one available sink.
- If all configured sinks fail or time out while writing, the operation fails.

Residual risk:

Deployments without audit enabled lose this control.

### T-12: trusted dealer abuse

Attack:

An authorized caller imports weak or unauthorized key material through trusted dealer flow.

Mitigation:

- Trusted dealer import is separately permissioned.
- Imported keys are checked against their declared algorithm, authorities, policy, and audit requirements.
- Stored key records are integrity-protected.

Residual risk:

Trusted dealer mode requires the importer to supply valid key material. Use it only for migration or recovery flows that need it.

### T-13: key lifecycle abuse

Attack:

An attacker rotates, refreshes, destroys, or runs consistency repair on a key to cause denial of service or move the key into an unexpected state.

Mitigation:

- Lifecycle operations use separate permissions.
- Destructive operations are audit-logged.
- Key metadata and active generations are integrity-protected.
- Refresh and rotation write a new signed generation.
- Threshold destroy commit and cancellation messages are accepted only from the peer that prepared the signed destroy session.
- ECC refresh reshapes the existing secret shares without changing the public key. Rotate creates new key material.
- ML-DSA refresh copies each peer's existing share and public key into the new generation unchanged. It does not replace shares or refresh cryptographic material. ML-DSA rotate runs a new DKG and creates a new key.
- Consistency repair is an explicit API, not part of normal signing flow.

Residual risk:

Authorized lifecycle operators can still break availability. A compromised ML-DSA share remains compromised after refresh. Use rotate when new cryptographic material is required. Keep lifecycle permissions narrower than signing permissions.

### T-14: browser client exposure

Attack:

An attacker uses the UI to trigger privileged operations from a browser session.

Mitigation:

- API callers must use the configured authentication.
- Browser-originated operations require the same permissions and approvals as other clients.
- The external frontend operator controls CSP and browser credential storage.

Residual risk:

A compromised frontend or stolen browser token can act with the operator's permissions.
Restrict frontend access and avoid persistent browser storage of privileged tokens.

### T-15: probabilistic ML-DSA signing exhaustion

Attack or failure:

Threshold ML-DSA attempts may repeatedly fail rejection sampling even when peers follow the protocol. An attacker can amplify the cost by submitting many authorized signing requests.

Mitigation:

- Each retry creates fresh session state and fresh signing randomness.
- `keeper.session.mldsa.max-rounds` bounds complete signing attempts. It defaults to `12`.
- Session expiry and caller-side deadlines bound retained state and end-to-end latency.
- Exhaustion fails closed with `SESSION_MAX_ROUNDS_EXCEEDED`. No signature is returned.

Residual risk:

Threshold ML-DSA is probabilistic and does not provide a hard success-latency guarantee. Exhaustion with empty `dead` and `imposters` sets is not proof of corruption. Monitor retry counts and latency. Increasing the maximum number of attempts may improve the chance of success, but uses more resources and increases worst-case response time.

### T-16: integration artifact in production

Attack:

An operator deploys the integration image, exposing the failure-injection module used to corrupt, demote, delete, or replace test key state.

Mitigation:

- Regular `shadowJar` and `dockerBuild` include only selected production platforms and features.
- `:integration-tests:failure-injection` is wired only into `shadowJarIntegration` and `dockerBuildIntegration`.
- The integration image uses the separate `exploit/tkeeper:dev` tag.

Residual risk:

Build separation cannot prevent an operator from deploying the wrong artifact. Production admission and release policy must reject the integration jar and `exploit/tkeeper:dev` image.

### T-17: downstream proof misuse

Attack:

A downstream service accepts a signature for the wrong identity or executes a payload that differs from the approved intent. Unsigned fields and replayed proofs can also cause unauthorized execution.

Mitigation:

- Verifiers pin the expected identity or public key.
- The executed effect is reconstructed from the exact governed command.
- Security-relevant context is included in the signed intent or checked before execution.
- Nonces, expiry, sequence numbers, or idempotency keys are enforced where replay matters.
- Custom-authority integrations reject or ignore undeclared fields before execution.

Residual risk:

TKeeper cannot enforce a downstream path that misinterprets or bypasses its proof. Cryptographic validity does not establish business validity, freshness, or correct environment by itself.

### T-18: native library substitution or silent system fallback

Attack:

An attacker changes or removes a packaged native resource while leaving the trusted bootstrap intact. They can also arrange system library search paths so startup fallback loads a substituted library. That library could access key material or alter cryptographic and storage operations in the Keeper process.

Mitigation:

- Keeper loads native libraries before creating services.
- Build-generated, compiled SHA-256 digests bind the embedded GMP, libsodium, secp256k1, and RocksDB JNI resources to the trusted build. Packaging rejects missing, changed, or additional managed resources relative to that inventory.
- Startup verifies the extracted file before loading it. Missing, unlisted, modified, unreadable, or unloadable embedded binaries fail startup without system fallback, including when the system flag is enabled.
- System loading requires `-Dkeeper.native.allow-system=true` and the absence of an expected embedded variant for the current platform. Embedded variants retain priority when the flag is enabled.

Residual risk:

System libraries are deliberately not digest-checked when fallback is explicitly enabled. The flag is an operator trust decision, including for images on platforms without bundled crypto natives. This control covers these four app bootstrap libraries. It is not a global restriction on JVM native loading. The JVM, OS loader, transitive native dependencies, other native-using dependencies, build infrastructure, full artifact provenance, and protection of extracted files against a compromised host remain trusted deployment inputs. An attacker who can replace the compiled verifier and expected digests or control the running process is outside this control's boundary.

### T-19: weak or unavailable randomness

Weak or predictable randomness can expose key material or cause unsafe nonce reuse. A faulty or unavailable provider can also stop key operations.

- Keeper and Anvil use a shared HMAC-DRBG with SHA-256 for key material, protocol nonces, and operation IDs. The generator takes 48 bytes from the JVM strong random provider and appends 48 bytes from the PKCS#11 generator when configured. [Entropy configuration](../deployment/configuration.md#entropy-sources)
- Keeper reseeds the shared DRBG at startup and before every request for random bytes. The DRBG draws fresh bytes from every configured source at instantiation and on every reseed, including automatic reseeds by Bouncy Castle. Caller-supplied bytes enter as additional input.
- Keeper checks instantiation, reseeding, and generation against a fixed NIST vector before installing the shared generator. The check runs every hour after the server starts. Each test uses a separate generator instance and pauses normal random output while it runs. A mismatch stops startup or disables random output for the life of the process. [NIST test vectors](https://csrc.nist.gov/Projects/Cryptographic-Algorithm-Validation-Program/Random-Number-Generators) and [DRBG health testing](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-90Ar1.pdf#page=74)
- An unavailable configured source fails startup or the current request. Keeper can retry that source in a later request. Invalid sample lengths and explicit health failures latch the generator in a failed state. A generic provider error can conceal a device health failure and is handled as source unavailability.

At 256-bit security strength, instantiation without a separate nonce requires at least 384 bits of entropy. Reseeding requires at least 256 bits. Use the validated entropy estimate for the output of the configured provider API. [Nonce requirements](https://csrc.nist.gov/pubs/sp/800/90/a/r1/final)

- If Keeper uses only the OS source, its 48-byte sample meets the entropy requirement when the source is validated under `SP 800-90B` and the sample supplies at least 384 bits at instantiation or 256 bits at reseed.
- If Keeper uses OS and HSM entropy, both sources must be validated under `SP 800-90B` and independent of each other. Their combined input meets the entropy requirement when the sum credited under the selected `SP 800-90C` construction reaches the same thresholds. [Entropy accounting](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-90C.pdf#page=40)

Noise-source health checks belong to the entropy providers.

### T-20: timing leakage in cryptographic operations

TKeeper's signing primitives use constant-time routines for secret scalar arithmetic across all supported curves. Key tweaks use fixed-width scalar import and modular addition. Plain and threshold ML-DSA use constant-time, fixed-width polynomial arithmetic. In GG20's MtA exchange, Paillier uses variable-time arithmetic to compute CRT residues during decryption (`mpz_tdiv_q` and `mpz_mod`) and to compute `lcm(p - 1, q - 1)` during biprime proof generation. Peers verify the proof using public inputs. [Anvil timing threat model](https://github.com/exploit-org/anvil/blob/main/THREAT_MODEL.md#441-timing-leakage-on-secret-operations)

Each GG20 participant generates a fresh Paillier key pair at session start. With `t` participants, the MtA exchange performs at most `2(t - 1)` decryptions per key. Even in a 40-participant session with 78 decryptions per key, recovering `p` and `q` appears impractical for a passive observer on the same host who sees only the total duration of each decryption.

### T-21: accidental bypass of build boundaries

When adding a feature, a developer can accidentally break an existing security guarantee by omitting a required guard or calling a protected operation directly from a request handler.

- The build checks that the modules and required security components match the selected profile. Required components include approval guards and the DRBG self-test that runs at startup.
- Keeper starts with the service registry generated for that profile. Runtime service discovery and late binding are off. Bytecode checks restrict registry creation to the Keeper bootstrap.
- Bytecode checks reject unauthorized calls to protected operations and storage APIs. The artifact profile also rejects forbidden classes and code references. Packaging runs the checks against the final JAR.

The build, rules, and dependencies are trusted. Runtime authorization and peer verification remain necessary. [Build-time security](build-time-security.md)

### ECC share recovery

ECC recovery hides an honest helper's contribution from a target colluding with up to
`t - 2` helpers. A malicious helper can stop recovery without the result identifying which helper caused the failure.

Recovery retries reuse the contribution for that session. New sessions use fresh random
masks. The signed session context prevents reuse across different targets or helper sets.
Reusing a mask across those contexts could expose a helper's share.

Treat recovery hosts as part of the key-custody boundary because blinding protects specific calculations within the recovery operation. [Timing leakage](#t-20-timing-leakage-in-cryptographic-operations)

## Security properties

| Property | Mechanism |
| --- | --- |
| No unilateral key use in threshold mode | `t-of-n` threshold protocols |
| No key reconstruction during threshold signing | FROST, GG20, and threshold ML-DSA use shares |
| Raw signing isolated | exclusive `arbitrary` authority and a check against changing concrete authorities to `arbitrary` |
| Typed signing policy | authorities validate command fields before signing |
| Authority immutability | digest-pinned OCI references |
| Binding for four-eye approvals | approver signatures over operation hash |
| Four-eye replay protection | single-use coordinator nonce and persistent per-follower attempt IDs and budgets |
| Byzantine detection | protocol proofs and imposter reporting |
| Sealed state | protected operations refused until unseal |
| Storage confidentiality | DEK/KEK envelope encryption |
| Storage integrity | signed key and metadata records |
| Audit integrity | integrity-key signatures over encoded events |
| Shared random generator detects known-answer and reported source failures | startup and hourly DRBG tests, required configured inputs, process-lifetime failure latch |
| Production build boundaries | selected-profile inventory, mandatory security components, bytecode checks for protected calls |
| Embedded native integrity and fail-closed selection | compiled SHA-256 inventory, verification before load, explicit system opt-in only for absent variants |

## Operational checklist

- Use short-lived JWTs.
- Configure the expected JWT issuer and audience explicitly.
- Do not enable dev token mode in production unless its risk is explicitly accepted and its token and permissions are protected as production credentials.
- Avoid broad wildcard permissions.
- Treat `arbitrary` keys as raw signing keys.
- Use digest-pinned OCI authorities.
- Keep native system fallback turned off where embedded variants exist. Where explicitly enabled, secure the system JNI/crypto libraries and their loader paths.
- Verify release artifact provenance. Embedded digests rely on a trusted build and bootstrap.
- Review Asset Inventory exports.
- Distribute Shamir shares across separate operators.
- Restrict HSM, AWS KMS, and Google KMS access to TKeeper identities.
- Enable audit with more than one sink.
- Watch `imposters` and `dead` fields after failed threshold operations.
- Put rate limiting in front of public endpoints.
