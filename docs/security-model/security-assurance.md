# Security assurance

The functional suites exercise signing, authorization, transport,
storage, lifecycle operations, and recovery in multi-node TKeeper deployments.
Adversarial scenarios inject invalid protocol messages, replay requests, corrupt
stored state, and interrupt operations.

The functional suites contain 500+ test cases, including 100+ adversarial cases covering
malicious protocol input, authorization bypass attempts, replay, state corruption, and failure
injection.

The development topology uses a `2-of-3` quorum with storage, SoftHSM, restarts,
and injected protocol failures. Production tests use TLS, mTLS, peer signatures,
and per-peer SPKI pins in a three-node transport cluster and a `3-of-5` recovery
cluster. The transport tests cover JWT authentication and JSON Web Key Set rotation.

The Release Gate runs module tests, functional scenarios, artifact-isolation checks,
and both container builds on pull requests to `main` and pushes to `main`. A passing
revision confirms the tested cases for that artifact. The evidence below identifies
the scenarios and their limits.

## Security posture

The suites check that:

- threshold signing uses distributed shares.
- Peers reject invalid signer sets, proofs, contributions, and reused session state.
- Authority policy and approvals bind to the requested operation in the tested paths.
- Public TLS/JWT and peer mTLS/signatures reject tested identity and transport attacks.
- Storage mutations fail validation, and failed migrations leave the node sealed.
- Artifacts used for default production tests exclude development authentication, dry run,
  failure injection, and recovery.

## Evidence quality

| Evidence layer | How it is exercised | Security signal |
| --- | --- | --- |
| Distributed execution | Functional tests run multi-node Keeper clusters with key generation, shares, network calls, storage, and cryptographic implementations. | Exercises system boundaries and protocol composition across deployed components. |
| Production transport topology | The production image runs with generated PKI, TLS, mTLS, certificate pins, JWT validation, signing key set rotation, and connection-rejection cases. | Exercises deployed authentication and transport failure modes. |
| Protocol failure injection | A test-only module introduces one security-relevant mutation at a time into FROST, GG20, ML-DSA, and keeper protocol transitions. | Demonstrates rejection at the peer that consumes untrusted protocol data. |
| Failure contracts | Negative cases assert rejection reason and, where the protocol supports it, attribution of the malicious peer. | Detects regressions that crash or reject for the wrong reason. |
| Recovery checks | Every FROST, ML-DSA, and keeper-transition mutation is followed by a distributed signature. A separate 3-of-5 topology rebuilds ECC and ML-DSA histories on two damaged peers. | Confirms continued key use after rejected protocol input and checks full key-scoped state reconstruction. |
| Generative parser testing | Serialization properties generate inputs and shrink failures. A seeded Jazzer target explores malformed inputs in security-sensitive binary decoders. | Checks round-trip, canonical encoding, record binding, key-kind preservation, bounded parsing, and controlled rejection beyond hand-written examples. |
| Stateful protocol modeling | Lifecycle and protocol-state properties generate participant topologies, action sequences, and concurrent schedules. Jazzer targets cover the protocol state containers used by ECC DKG, PQC DKG, FROST, GG20, threshold ML-DSA signing, and ECC/PQC recovery payload handling. | Compares state containers against legal-transition, uniqueness, operation-isolation, order-independence, single-winner consumption, destroy-state, transcript-binding, and recovery-payload models. |
| Concurrency and crash recovery | The concurrency tests race eight simultaneous deliveries for one signing session or keeper protocol transition. Container-restart cases stop a keeper after FROST nonce generation, GG20 ephemeral initialization, or ML-DSA round 1. | Checks one-winner transitions, terminal session state, durable key state, safe session recreation, and post-failure signing. |
| Release isolation | The release gate runs module tests and functional scenarios. Container builds check that integration-only and explicit recovery code remain separate from the default artifact built for production. | Checks that production artifacts exclude the test harness and recovery endpoints unless recovery is selected. |

## Assurance by domain

| Security domain | Demonstrated assurance | Detailed evidence |
| --- | --- | --- |
| Threshold protocol integrity | Malformed signer sets, invalid transition order, sequential or concurrent replay, invalid proofs, transcript mutations, bad partial contributions, and consumed-state reuse fail closed across ECC/PQC DKG, FROST, GG20, and threshold ML-DSA. Generated and concurrent action schedules check the protocol state containers against explicit transition models. | [Threshold protocols](#threshold-protocols) |
| Byzantine tolerance and recovery | Invalid attributable FROST and GG20 contributions identify the responsible peer. An honest quorum continues where the protocol permits retry. Mismatched ML-DSA shares cannot produce a signature. Operator-selected helper consensus reconstructs ECC and ML-DSA histories on damaged peers without restoring destroyed secret material. | [Byzantine peers](#byzantine-peers-and-recovery) |
| Authentication and transport | Forged or malformed JWTs, missing permissions, TLS downgrade, unknown CAs, hostname mismatch, invalid client certificates, peer impersonation, and unsafe production configuration are rejected. | [Identity and transport](#identity-and-transport) |
| Intent, policy, and approvals | Authority confusion, typed-intent mutation, policy deletion, incomplete approvals, approval substitution, replay, and nonce races cannot authorize a tested protected operation. | [Authorization and policy](#authorization-and-policy) |
| Credential registry and enrollment | Independent permissions, exact refs, enrollment invitations, peer validation and durable commit certificates are checked against substitution, races, expiry, and writer failure. | [Approvers and WebAuthn enrollment](#approvers-and-webauthn-enrollment) |
| Key state and lifecycle | Signed-record tampering, relocation, pointer rollback, unsafe migration, conflicting lifecycle mutations, and invalid promotion state fail closed or preserve the documented identity invariant. Security-sensitive binary records have generative canonicality, binding, and malformed-input coverage. | [State and lifecycle](#state-lifecycle-and-audit) |
| Signature correctness | Threshold and mono outputs verify across supported ECC and ML-DSA paths. Modified signatures, payloads, ML-DSA components, and tweaks are rejected. | [Output integrity](#output-integrity) |
| Operational security | Credential rotation retains the last known good identity on invalid updates. Durable keys and HSM state persist across a tested keeper restart while process-local signing state is purged. MAC-authenticated audit records remain verifiable across restart and migration, and integration-only modules remain outside production artifacts. | [Operational controls](#operational-controls) |

## Adversarial protocol coverage

Each adversarial vector is reported as a separate JUnit invocation. The
FROST, GG20, and ML-DSA suite contains 82 negative cases and four valid
controls. Seeded generated GG20 cases are not included:

| Protocol | Malicious signing packages | Transcript or protocol-input mutations | Valid controls | Reported cases |
| --- | ---: | ---: | ---: | ---: |
| FROST | 6 | 13 | 1 | 20 |
| GG20 | 6 | 39 | 2 | 47 |
| Threshold ML-DSA | 6 | 12 | 1 | 19 |
| **Total** | **18** | **64** | **4** | **86** |

FROST commitments and signature shares are produced by a remote Keeper.
GG20 controls generate valid Paillier and zero-knowledge proof material before
each mutated input is sent to the production respondent. ML-DSA probes exercise
the stored-key commit/reveal state machine. The exact vectors and expected
failure contracts are listed in the [exact protocol vector catalog](#exact-protocol-vector-catalog).

Keeper protocol-order coverage adds seven failure-injection invocations:

| State machine | Reordered transition | Replay | Eight-way race | Reported cases |
| --- | ---: | ---: | ---: | ---: |
| ECC DKG | 1 | 0 | 0 | 1 |
| PQC DKG | 0 | 1 | 1 | 2 |
| FROST signing | 1 | 0 | 0 | 1 |
| GG20 signing | 1 | 0 | 0 | 1 |
| Threshold ML-DSA signing | 0 | 1 | 1 | 2 |
| **Total** | **3** | **2** | **2** | **7** |

These cases cross the internal peer transport. The race cases require one accepted transition and
seven rejected duplicates. Each case ends with a normal distributed signature.

## Protocol references

| Source | Failure cases covered by tests |
| --- | --- |
| [RFC 9591] and the [NCC Group Zcash FROST assessment] | Distinct and valid signer identities, exact commitment sets, participant binding, proof validation, partial-signature verification, and one-shot nonce state. |
| [BitForge GG18/GG20 finding] | Invalid Paillier modulus, generator, ciphertext, range proof, biprime proof, and no-small-factor proof inputs. |
| [CGGMP21 modulus-proof advisory], [CGGMP24 Pi-enc hardening], and [CGGMP24 aff-g hardening] | Multiplicative-group membership variants across Paillier ciphertexts, randomizers, range commitments, and Ring-Pedersen proof elements. Non-coprime biprime witnesses. |
| [Efficient Threshold ML-DSA] | Commit/reveal binding, exact round participants, malformed transcript rejection, and one-shot round state. |
| [NIST ACVP ML-DSA specification] | Independent mutation of the final signature commitment, `z`, hint, and message across ML-DSA-44, ML-DSA-65, and ML-DSA-87. |
| [Anvil Paillier proof tests] | Truncated and non-canonical binary inputs, degenerate zero-ciphertext proofs, concurrent state resurrection, session replay, consumed-state reuse, and in-flight keeper crash schedules. |

## Reproducing the assurance

Run the release gate:

```bash
./gradlew releaseGate
```

This builds both test images and runs module tests, artifact checks, and the functional suite.
For individual suites and fuzzing commands, see [Focused test scenarios](../../integration-tests/SCENARIOS.md).

## Deployment and operational boundaries

The following conditions require deployment or operational controls outside
the Keeper process:

- compromise of at least the configured threshold, or compromise of the host,
  HSM, cloud unseal authority, build pipeline, or deployment control plane.
- Broad denial of service, physical side channels, fault injection, entropy
  failure, and platform-specific constant-time behavior.
- Coherent full-database rollback without an external monotonic control.
- Unsafe authority policy, use of raw `arbitrary` signing where semantic
  governance is required, or a downstream verifier that ignores identity,
  intent, expiry, or replay requirements.

The [Threat Model](threat-model.md) specifies the corresponding trust
assumptions and mitigations. Exact test traceability continues below in
[Executable evidence](#executable-evidence).

## Executable evidence

This catalog maps each demonstrated security property to executable evidence
and records the exact adversarial protocol vectors. Threat identifiers refer
to the [Threat Model](threat-model.md). Evidence is revision-specific: the test
names identify the executable contract, while the release gate determines
whether that contract passes for an artifact.

### Threshold protocols

| Control boundary | Verified behavior | Evidence |
| --- | --- | --- |
| Coordinator-supplied signing package (T-7) | FROST, GG20, and threshold ML-DSA peers reject omission of the local participant, duplicate, undersized, or out-of-range participant sets, and sequential replay of an active session id. Under an eight-way concurrent replay, exactly one session is created and all seven duplicates receive `SESSION_ALREADY_EXISTS`. Each protocol/vector pair is independently reported. | [FailureInjectionTests]: `frostRejectsInvalidSigningPackage`, `gg20RejectsInvalidSigningPackage`, `mldsaRejectsInvalidSigningPackage` |
| FROST commitment and signature transcript (T-7) | A remote Keeper produces the commitment and signature share. The peer rejects changed proof material or malformed encoding. Identity mismatch and missing or duplicate contributions also fail. Separate cases check cross-context replay, changes to nonce commitments or signature shares, and reuse of consumed nonces. Attributable failures identify the remote peer. | [FailureInjectionTests]: `validFrostSigningTranscriptPasses`, `frostSigningTranscriptRejectsMaliciousInput` |
| GG20 MtA and Paillier input (T-7) | Valid transcripts pass on both supported GG20 curves. Small, even, or oversized moduli, invalid generator, zero, non-coprime, or out-of-range ciphertexts, non-coprime biprime witnesses, and mutated or truncated range, biprime, and no-small-factor proof material fail with attribution to the initiator. | [FailureInjectionTests]: `validGg20MtATranscriptsPassOnSupportedCurves`, `gg20MtARejectsMaliciousInput` |
| GG20 rounds after MtA (T-7) | Valid delta, gamma, Lambda, and Sigma messages pass. A changed point, opening, or proof and an out-of-range delta share are rejected and attributed to the sender. A changed partial signature is attributed to its signer. | [FailureInjectionTests]: `validGg20RoundMessagesPass`, `gg20RoundReceiversRejectAndAttributeMalformedMessages`. [GG20SigningRoundsTest](../../platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/signer/gg20/GG20SigningRoundsTest.kt) |
| Threshold ML-DSA commit/reveal transcript (T-7) | A valid stored-key transcript passes. Changed or truncated commitments and reveals, duplicate, missing, or out-of-range round senders, commitment-opening mismatch, and reuse of consumed round state fail closed as independently reported cases. | [FailureInjectionTests]: `validMLDSASigningTranscriptPasses`, `mldsaSigningTranscriptRejectsMaliciousInput` |
| Generated protocol-state transitions (T-7) | Valid threshold participant sets are order-independent. Omission, duplication, wrong size, and out-of-range mutation fail with the expected contract. FROST nonce pairs and shares remain operation-scoped and one-shot, GG20 MtA values remain per-peer unique and order-independent, and ML-DSA batches and round stores match explicit transition and destruction models across generated action sequences. Concurrent nonce/share/MtA/round-state races have exactly one winner. Closing the session map revokes each remaining value once. The map then rejects attempts to restore state. | [ProtocolStateMachineProperties]. [SecurityProtocolStateFuzzTest]. [MLDSAStateMachineProperties]. [MLDSAStateMachineFuzzTest]. [InMemoryTemporaryMapConcurrencyTest] |
| Keeper protocol transition order (T-7) | ECC DKG completion before computation, FROST signing before commitment collection, and GG20 signing before setup are rejected. PQC DKG and ML-DSA signing reject sequential round-1 replay. Among eight simultaneous round-1 deliveries, exactly one succeeds. Generated actions cover these production transition guards and failure rollback. | [FailureInjectionTests]: `keeperProtocolStateRejectsReorderedReplayAndConcurrentTransitions`. [KeeperProtocolStateFuzzTest]. [KeeperMLDSAProtocolStateFuzzTest] |
| In-flight keeper crash (T-7) | A keeper is restarted after FROST nonce generation, GG20 ephemeral initialization, or ML-DSA round 1. Persistent RocksDB and HSM key state survive, but the process-local session cannot resume and returns `SESSION_NOT_FOUND`. The same session id can then be created and cleared safely, followed by a valid distributed signature. | [FailureInjectionTests]: `inFlightProtocolStateDoesNotSurviveKeeperRestart` |
| Supported protocol paths | Threshold and mono signing and verification execute across GG20 ECDSA, FROST Schnorr/BIP-340/Taproot, threshold Ed25519, and ML-DSA-44/65/87, including supported tweak paths. | [SignatureTests]: scheme-specific sign/verify tests. |

The FROST participant, proof, commitment-set, signature-share, duplicate, and
nonce-consumption invariants execute in the ciphersuite-independent shared
signing state machine. Ciphersuite-specific valid signing and verification
paths are covered in [SignatureTests].

### Byzantine peers and recovery

| Failure mode | Verified behavior | Evidence |
| --- | --- | --- |
| Corrupted FROST share (T-7) | A peer with internally coherent but incorrect local share and commitments initializes from its own stored public state. Its invalid contribution is then rejected and attributed while an honest threshold still produces a verifiable Schnorr signature. | [FailureInjectionTests]: `corruptedKeyMaterialOnOnePeerDoesNotForgeOrStopThreshold` |
| Corrupted GG20 share (T-7) | A peer with internally coherent but incorrect local share and commitments initializes from its own stored public state. Its invalid contribution is then rejected and attributed while an honest threshold still produces a verifiable ECDSA signature. | [FailureInjectionTests]: `corruptedEcdsaKeyMaterialOnOnePeerDoesNotForgeOrStopThreshold` |
| ML-DSA public side-state mismatch (T-7) | A peer whose stored aggregate public state has been changed cannot silently contribute. The coordinator retries with a peer whose stored state passes validation. | [FailureInjectionTests]: `tamperedMLDSAPublicKeySideStateRetriesWithHealthyPeer` |
| ML-DSA quorum share mismatch (T-7) | A quorum assembled from shares belonging to different keys cannot produce a signature. | [FailureInjectionTests]: `mismatchedMLDSAPartySharesCannotProduceSignature` |
| Damaged peer reconstruction (T-9, T-13) | In a production-TLS 3-of-5 cluster, two peers with complementary missing, rolled-back, and corrupted ECC/ML-DSA state are rebuilt from three explicit healthy helpers. Helper disagreement fails before writes. Recovery restores metadata, policy, authorities, public side-state, history, owner indexes, and active signing while destroyed generations remain without secret material. A forced mid-transaction failure rolls back, and a prefix-adjacent key remains unchanged. | [RecoveryFailureInjectionTests]: `recoversComplementaryDamageAndHistoryAcrossTwoPeers` |

### Identity and transport

| Attack or failure | Verified behavior | Evidence |
| --- | --- | --- |
| Forged or malformed production JWT (T-1) | Missing token, malformed JWT, missing or unknown `kid`, bad signature, RS256/HS256 confusion, invalid issuer, audience or lifetime, and missing or blank subject are rejected with `401`. The development token is not accepted by the production topology. | [ProductionTransportSecurityTests]: `protectedEndpointRejectsMissingJwt`, `developmentTokenHeaderCannotAuthenticateProductionTopology`, `rejectsInvalidJwtVariants` |
| Authenticated principal without permission (T-2) | A valid identity without the required permission is rejected with `403` on a representative protected control-plane endpoint. | [ProductionTransportSecurityTests]: `authenticatedPrincipalWithoutPermissionIsDenied` |
| Over-privileged token from another issuer (T-2) | A token is checked only with its own issuer's keys, and its permissions are capped by that issuer's `claims.permissions.limit`. On a local HTTP server, a route outside the limit returns `403` before its handler runs, even when the token grants it. The limit never adds a permission the token lacks, and each peer applies its own configured limit to a forwarded token, not the coordinator's. Empty, deny-only, double-minus and non-`tkeeper.` limits fail startup. Module tests, not the functional cluster. | [JwtIssuersTest]. [IssuerLimitHttpTest]. [ForwardedActorLimitTest] |
| Public transport downgrade or impersonation (T-1) | The public API accepts TLS 1.2 and 1.3, refuses plaintext on the TLS port, and clients reject unknown CAs and hostname mismatch. | [ProductionTransportSecurityTests]: `publicApiNegotiatesEverySupportedProductionTlsProtocol`, `plaintextCannotBeUsedOnPublicTlsPort`, `publicCertificateFromUnknownCaIsRejected`, `publicCertificateHostnameMismatchIsRejected` |
| Peer transport impersonation (T-7) | The internal listener requires an appropriate CA-trusted client certificate and client-auth EKU. A CA-trusted outsider still fails signed peer authentication. Outbound peers reject unknown CAs, hostname mismatch, and swapped per-peer SPKI pins. | [ProductionTransportSecurityTests]: `internalListenerRequiresClientCertificate`, `internalListenerRejectsClientCertificateFromUnknownCa`, `internalListenerRejectsCertificateWithoutClientAuthEku`, `caTrustedClientCertificateStillRequiresSignedPeerAuthentication`, `outboundPeerTlsRejectsServersFromUnknownCa`, `outboundPeerTlsRejectsServerHostnameMismatch`, `swappedPeerPinsBreakProtocolAndRestoringPinsRecoversIt` |
| Unsafe production security configuration | Startup fails when public or peer TLS is off, or for insecure peer, key set, or OIDC URLs. It also fails for peer URLs with credentials or fragments, missing internal client authentication, and duplicate or malformed peer identities and pins. | [ProductionTransportSecurityTests]: `rejectsUnsafeProductionStartupConfiguration` |
| Credential disclosure | Private test credentials are checked for absence from container logs. | [ProductionTransportSecurityTests]: `privateCredentialsNeverAppearInContainerLogs` |

### Authorization and policy

| Attack or failure | Verified behavior | Evidence |
| --- | --- | --- |
| Authority downgrade or type confusion (T-3, partial T-4) | Raw `arbitrary` authority cannot be mixed with OCI authorities or declared by an OCI authority document. Empty, duplicate, malformed, missing-reference, reserved-document-id, unsupported, command-unattached, and artifact-type-mismatched authorities fail closed. | [AuthorityPolicyTests]: `rejectsAuthorityThatIsNotAllowedForKey`, `rejectsArtifactTypeThatDoesNotMatchAuthorityType`, `rejectsGenerateWithArbitraryMixedWithOciAuthority`, `rejectsOciAuthorityWithArbitraryType`, `rejectsDuplicateAuthorityIdsOnGenerate`, `rejectsGenerateWithEmptyAuthorities`, `rejectsGenerateWithInvalidAuthorityId`, `rejectsOciAuthorityWithoutReference`, `resolvesAuthorityIdFromTheDocument`, `rejectsOciDocumentUsingReservedArbitraryId`, `rejectsUnsupportedAuthorityTypeBeforeCreatingKey`, `verifyRejectsMalformedEvmMaterialWithoutResolvingAuthority` |
| Turned off arbitrary authority (T-3) | A keeper with `arbitrary` turned off rejects both creation of a raw-signing key and signing with an existing key whose stored authority is `arbitrary`. | [ArbitraryAuthorityConfigTests]: `rejectsArbitraryKeyCreationWhenDisabled`, `rejectsArbitrarySigningForExistingKeyWhenDisabled` |
| Typed intent or effect-policy bypass (T-5) | Allowed commands sign while policy violations are denied for custom payments, EVM native/ERC-20 transfer, approval, `transferFrom`, vault operations, Bitcoin spend, and X.509 issuance. Unknown fields, wrong types, wrong principals, and over-limit amounts are exercised. | [AuthorityPolicyTests]: `deniesTypedCommandRejectedByAuthorityPolicy`, `rejectsTypedCommandWithUnknownField`, `rejectsTypedCommandWithWrongFieldType`, `deniesEvmErc20ApprovalWhenAmountExceedsPolicy`, `deniesEvmErc20TransferFromWhenOwnerDoesNotMatchPolicy`, `deniesEvmVaultWithdrawWhenRecipientDoesNotMatchPolicy`, `deniesBitcoinSpendRejectedByAuthorityPolicy`, `deniesX509TbsCertificateRejectedByAuthorityPolicy` |
| X.509 signature algorithm confusion (T-5) | A TBS is signed only when its `signature` OID matches the issuer key, such as ML-DSA of the same parameter set. Another key family, another ML-DSA parameter set, HashML-DSA, unknown algorithms, and AlgorithmIdentifier parameters are rejected. Threshold and mono ML-DSA and threshold P-256 certificates verify with the JDK, and ECC-only, PQC-only, and mixed chains validate with Bouncy Castle PKIX. | [X509AuthorityTests]: `thresholdMldsaIssuesCertificateVerifiedByJdk`, `monoMldsaIssuesCertificateVerifiedByJdk`, `thresholdEcdsaIssuesCertificateVerifiedByJdk`, `rejectsTbsSignatureAlgorithmOfAnotherKeyFamily`, `rejectsTbsSignatureAlgorithmParameters`; [X509CertificateIssuanceTest]; [X509SignatureResolverTest] |
| JWT claim, caller, or lifetime substitution (T-5, T-17) | Threshold tokens verify with an independent JOSE library. An agent cannot obtain a token for another subject, directly, through a mandate, or with another agent's approved request. Changed issuer, audience, role, lifetime, and undeclared claims are rejected. A coordinator with a weakened policy cannot reach the threshold. JWT and payment authorities cannot share a key. | [JwtAuthorityTests]: `thresholdKeyIssuesAStandardToken`, `agentCannotRequestATokenForAnotherSubject`, `approvedRequestCannotBeUsedByAnotherAgent`, `policyAndTokenLimitsRejectChangedClaims`, `mandateKeepsTheCallerAndRequiresApproval`, `weakenedPolicyOnTheCoordinatorCannotIssueAToken`, `jwtAuthorityRequiresItsOwnP256Key`; [JwtIssuanceTest] |
| SSH certificate scope or reuse (T-5) | OpenSSH accepts threshold and mono P-256 and Ed25519 certificates and runs the approved forced command instead of the requested one. Missing principals, lifetimes above 24 hours, expired certificates, another CA key, and tweaks are not signed. A request that names the CA key from before a rotation is rejected. An agent cannot obtain a certificate for another subject, directly or through a mandate. Another account and an expired certificate cannot log in. A certificate stays usable until it expires. The test host stops a second run by consuming a request id. | [SshAuthorityTests]: `openSshRunsOnlyTheApprovedCommandForEveryAuthorityKey`, `certificateRemainsUsableAndTheHostStopsTheSecondRun`, `certificatesOutsideThePolicyAreNotSigned`, `certificatesOutsideTheFormatAreNotSigned`, `certificateDoesNotAuthenticateAnotherUser`, `certificateStopsAuthenticatingAfterItsExpiry`, `rotatedKeySignsOnlyRequestsThatNameItsCurrentAuthorityKey`, `tweakedKeysDoNotSignCertificates`; [SshCertificateSubjectTests]: `everyCoordinatorIssuesCertificatesOnlyForTheCaller`, `mandateKeepsTheCertificateSubject`; [SshCertificateInputTest]; [SshCertificateComposerTest] |
| Dry-run policy bypass (T-1, T-3, T-5) | The optional endpoint reports allow, deny, and four-eye-control decisions with approval requirements. Authentication is required. Key identifiers must be valid and present, and the authority must be assigned to the key. | [DryRunTests]: `returnsAllowForAcceptedCommand`, `returnsDenyAsEvaluationResult`, `returnsAllowWithRequirementsForFourEyeControl`, `requiresAuthentication`, `rejectsInvalidKeyId`, `rejectsMissingKey`, `rejectsAuthorityNotAssignedToKey` |
| Four-eye bypass or incomplete approval group (T-6) | Sign, refresh, rotate, and destroy fail without required proofs. Replaced approver sets invalidate old proofs. Approvals must satisfy each matching authority group. Key and authority requirements are cumulative. | [FourEyeControlTests]: `ensureSignRequiresProofs`, `ensureRefreshRequiresProofs`, `ensureOldKeySetNoLongerWorks`, `ensureRotateRequiresProofs`, `authorityPolicyRequiresEveryMatchingApprovalGroup`, `keyAndAuthorityPoliciesShareOneApprovalNonce`, `lenientFourEyeControlAppliesToDestroy` |
| Public approval substitution, replay, or race (T-6) | Changing an approved command invalidates its proof. Concurrent submissions with the same approval nonce yield only one admission. Consumption survives coordinator restart. | [FourEyeControlTests]: `authorityPolicyBindsProofsAndRejectsReplay`, `approvalNonceIsConsumedAtomically`, `approvalNonceRemainsConsumedAfterCoordinatorRestart` |
| Authority downgrade (T-3) | Refresh and rotation can retain `arbitrary`. Existing concrete authorities block a change to `arbitrary` at admission and when Keeper writes or promotes the pending generation. | [KeyAuthorityTransitionTest](../../platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/lifecycle/KeyAuthorityTransitionTest.kt) |
| Threshold approval attempts (T-6) | A follower rejects duplicate attempt IDs after reopening its database and admits fresh IDs within its budget and the original deadline. Invalid requests and rolled-back admissions leave the budget available. | [FourEyeApprovalGuardTest](../../src/test/kotlin/org/exploit/keeper/tests/control/FourEyeApprovalGuardTest.kt), [NonceStoreTest](../../src/test/kotlin/org/exploit/keeper/tests/grant/NonceStoreTest.kt) |
| WebAuthn method or challenge substitution (T-6) | Raw signatures cannot replace WebAuthn proofs or vice versa. Changed operations, receipt metadata, nonces, and timestamps fail. Repeated proofs cannot add votes. Invalid or incomplete proofs leave the nonce usable, and concurrent valid submissions admit one operation. | [FourEyeWebAuthnTests]: `webAuthnCannotApproveKeyOnlyPolicyEvenWithTheSameKey`, `operationAndReceiptTamperingFailClosed`, `receiptSignatureMetadataCannotBeTamperedWith`, `proofsCannotBeMovedToAnotherNonceOrTimestamp`, `repeatedProofsCannotSupplyASecondVote`, `invalidAssertionAndIncompleteQuorumDoNotConsumeTheNonce`, `concurrentExternalReplayAdmitsOnlyOneRequest` |
| Pinned credential replacement (T-6) | New versions and metadata updates do not change active policy. Missing descriptors on a follower stop activation. Duplicate inline/ref keys fail. One-of-one and one-of-many policies still reject method substitution and replay. | [ApproverReferenceTests]: `metadataAndNewRegistrationDoNotChangeExistingPolicyAndWriterIsNotNeededForSigning`, `missingDescriptorOnFollowerPreventsTargetGenerationActivation`, `duplicateKeysAndUnavailableReferencesIncludingUnusedAuthorityApproversFailBeforeCreation`, `oneWebAuthnApprovesOneOfOneStrictPolicyWithoutMethodSubstitutionOrReplay` |
| Approval deadline renewal | Repeated preparation and execution retain the original deadline. Insufficient proofs and success report the same seconds-based header. An expired window cannot obtain a new challenge. | [ApprovalExpirationTests]: `repeatedPreparationReportsTheOriginalApprovalDeadlineInSeconds`, `missingProofsAndSuccessfulExecutionReportTheSameDeadline`, `expiredApprovalWindowIsReportedWithoutIssuingANewChallenge` |
| WebAuthn with operation mandates | Primary-authenticated preparation and JWT or mandate execution use the same approval checks. Invalid proofs leave a mandate available for a valid submission. Mandates cannot read, register, or update registry entries. | [MandateTests]: `webAuthnApprovalsWorkWithJwtAndOneTimeMandates`, `operationMandatesCannotReadRegisterOrUpdateApprovers` |
| Single-peer policy tampering (T-3, T-5, T-6) | Mutating the coordinator's authority or deleting its four-eye or expiry policy does not reach threshold. A quorum of peers with valid stored policy still accepts a valid command when one non-coordinator peer has missing or swapped authority metadata. | [FailureInjectionTests]: `arbitraryAuthorityInjectedOnOneCoordinatorPeerDoesNotReachThreshold`, `authoritySwappedOnCoordinatorCannotAuthorizeDifferentCommand`, `fourEyePolicyDeletedOnCoordinatorStillRequiresPeerApprovals`, `expiredApplyPolicyClearedOnCoordinatorStillBlocksAtPeers`, `validCommandStillSignsWhenOnePeerRemovedAuthorities`, `validCommandStillSignsWhenOnePeerSwappedAuthorities` |
| Coordinator role boundary (T-13) | DKG, signing, destroy, and consistency mutation requests sent to a non-coordinator are rejected with `NOT_COORDINATOR`. | [CoordinatorDisabledTest]: `ensureDkgDisabled`, `ensureSignaturesDisabled`, `ensureDestroyDisabled`, `ensureConsistencyFixDisabled` |

### Approvers and WebAuthn enrollment

| Attack or failure | Verified behavior | Evidence |
| --- | --- | --- |
| Registry permission confusion | Read, register and metadata permissions are independent. Concurrent owners and stale metadata revisions cannot overwrite one another. Malformed descriptors or metadata cannot create a record. | [ApproversTests]: `registrationReadingAndMetadataHaveIndependentPermissions`, `concurrentRequestsCannotCreateTwoOwnersOrLoseMetadataUpdates`, `malformedDescriptorsAndMetadataCannotCreateARecord` |
| Enrollment credential substitution | Finish requires both JWT and invitation. Another authenticated recipient may finish without registry permissions. The pinned id and metadata remain fixed. Tests reject invitations exchanged between ceremonies and competing attempts to consume an invitation with different credentials. | [WebAuthnApproversTests]: `finishRequiresJwtOnEveryPeerWithoutConsumingTheInvitation`, `registrarIssuesInvitationAndAnotherAuthenticatedPersonFinishesWithoutRegistryPermissions`, `finishCannotOverrideThePinnedApproverOrMetadata`, `invitationCannotBeSwappedBetweenApproversOrCeremonies`, `competingCredentialsCannotConsumeTheSameInvitationThroughDifferentPeers` |
| Invalid ceremony or ambiguous JSON | Wrong challenge, origin, RP, ceremony type, UP/UV flags, key, credential id, cross-origin data and unrequested extensions are rejected. Duplicate JSON fields and trailing values cannot consume a valid invitation. A corrected response still succeeds. | [WebAuthnApproversTests]: `invalidRegistrationResponsesNeverCreateAnApproverOrConsumeTheValidSession`, `ambiguousWireJsonCannotConsumeAValidInvitation` |
| Forged registry writer | Followers reject writes without the original actor's permission and reject use of the invitation path for another command. A peer-signed finish with missing or invalid JWT fails without consuming the invitation. | [ApproverProtocolFailureTests]: `followersRejectUnauthorizedWritesThroughPrimaryAndInvitationEndpoints`, `writerRejectsPeerSignedFinishWithoutAValidJwtAndLeavesTheInvitationUsable` |
| Expiry, unavailable member, or writer crash | Expired enrollment does not create a record. An unavailable member prevents registration. Fully prepared enrollment survives writer loss, expiry and survivor restart, then converges after the writer returns. | [ApproverProtocolFailureTests]: `expiredWebAuthnChallengeCannotCreateARecordOnAnyNode`, `survivorsCompleteFullyPreparedRegistrationAfterWriterStopsAndChallengeExpires`. [WebAuthnApproversTests]: `unavailablePeerPreventsAnyRegistrationAndValidSessionCanBeRetriedAfterRecovery` |
| Registry write blocking signing | A held follower PREPARE blocks the registry mutation while signing with an existing ref, registry reads, and readiness checks complete. | [ApproverProtocolFailureTests]: `signingAndReadsCompleteWhileRegistryWriterWaitsForAnotherNode` |
| Recovery and promotion state loss | Promotion transfers refs and active enrollment sessions even without key sets. Share recovery restores the global registry with key state. The injected mid-transaction failure preserves both. | [ApproverPromotionTests]: `promotedKeyRetainsReferencePolicyAndAcceptsNativeWebAuthnOnAnotherPeer`, `monoRegistryAndActiveWebAuthnCeremoniesTransferEvenWhenThereAreNoKeySets`. [RecoveryFailureInjectionTests] |
| Registry audit context tampering | Registration and metadata revisions survive SDK decoding and audit verification. Changing the recorded revision invalidates the event MAC. | [ApproversTests]: `registryWritesHaveSignedAuditContextsThatSurviveSdkRoundTrips` |
| Discovery information disclosure | Identity catalog results follow signing permission without inventory access. Catalog requests require authentication. Responses prevent caching, and sealed nodes reject the requests. Runtime configuration requires authentication without an extra permission and remains readable while sealed. | [IdentityCatalogTests]. [KeeperConfigurationTests] |

The WebAuthn fixtures generate and mutate authenticator responses in software.
Browser interaction and physical authenticators require separate tests, as do hardware
key custody and checks that credentials belong to different people.

Assertion verification does not use counters for clone detection.
The writer-loss test covers a proposal fully prepared by every member. It does not authorize
committing a partial proposal after expiry or establish availability during arbitrary partitions.

### State, lifecycle, and audit

| Attack or failure | Verified behavior | Evidence |
| --- | --- | --- |
| Stored-record tampering, relocation, or pointer rollback (T-9) | Changed metadata and signed generations are exposed as tampered. Moving a location-bound active record, restoring an old generation pointer, or mixing legacy and signed storage fails closed with `TAMPERED_KEEPER`. | [FailureInjectionTests]: `tamperedMetadataIsVisibleInInventory`, `tamperedSignedKeyGenerationIsFlaggedInInventory`, `relocatedSignedActiveRecordFailsClosed`, `rolledBackGenerationPointerFailsClosedWithoutFallback`, `refreshRejectsMixedLegacyAndSignedStorage` |
| Malicious or mixed migration state (T-9, T-13) | Migration refuses non-empty targets and synthetic roots. A failed migration does not commit changes and leaves the keeper sealed across restart. Protected operations remain unavailable. Valid migration runs once and preserves key and audit state. | [LegacyStorageMixedStateTests]: `migrationRefusesToOverwriteNonEmptyTargetStore`. [LegacyStorageUntrustedRootTests]: `migrationRejectsRandomAuthenticatedDataWithSyntheticPointer`. [LegacyStorageMigrationTests]: `v211V1KeyStorageMigratesOnceBeforeRefreshAndRotate` |
| Destructive or conflicting lifecycle mutation (partial T-12, T-13) | Duplicate create/import, invalid imported encoding, algorithm-changing refresh, and current-generation destruction fail. Old-generation destruction propagates across peers. | [KeyImportTests]: `invalidBase64ImportFails`, `duplicateImportFails`. [KeyLifecycleTests]: `duplicateCreateFails`, `refreshMLDSAWithDifferentAlgorithmFailsWithoutChangingGeneration`, `destroyActualGenerationFails`, `ensureDestroyedSecp256k1KeyGenerationOnAllKeepers` |
| Concurrent DKG and signing | Admitted FROST sessions complete with their original generation across refresh and rotation. ML-DSA sessions retain their selected generation and reject round replay. Duplicate DKG and consistency repair cannot remove another active attempt or its pending state, including after a partially successful remote initialization. | [KeyLifecycleConcurrencyTests](../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/KeyLifecycleConcurrencyTests.kt) |
| Generation change during authorization | Generation and metadata are captured together. A change before admission rejects the request. Admitted signing stays on the captured generation. DKG rejects a target derived from a generation promoted after authorization. | [SigningGenerationRaceTest](../../platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/lifecycle/SigningGenerationRaceTest.kt). [KeyGenerationAuthorizationRaceTest](../../platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/lifecycle/KeyGenerationAuthorizationRaceTest.kt) |
| Mono-to-threshold promotion | Promotion preserves the active identity while destroying mono history. Threshold use requires a restart. | [QuorumPromotionTests]: `promoteMonoKeeperAndRequireRestart`, `promotedInventoryKeepsMetadataAndDestroysMonoHistory`, `promotedKeysSignAndVerifyAsThresholdKeys` |
| Interrupted import and promotion | A retry compensates an undecided attempt or finalizes its saved commit. Compensation restores an empty recipient and preserves unrelated key state. Late deliveries cannot recreate a reverted import. | [ImportRecoveryTests] stops the coordinator before and after commit. [ImportRecoveryTest] checks ownership, expiration, and changes to the captured state. |
| Inventory query scope | Inventory requests must identify the logical key when selecting history and use cursors within that scope. Owner filters restrict results to records belonging to the specified owner. | [InventoryIndexTest]: `inventoryHistoricalRequiresLogicalId`, `inventoryRejectsCursorOutsideLogicalScope`, `historicalInventoryForMismatchedOwnerReturnsEmptyPage`, `monoInventoryIndexesOwnerAndValidatesCursors` |
| v5 audit integrity (partial T-11) | The authorized verifier accepts a local MAC and rejects changes to the event, peer ID, format, or key version. | [ProtectedReadPermissionTest](../../src/test/kotlin/org/exploit/keeper/tests/permission/ProtectedReadPermissionTest.kt). Persistence across restart remains a functional test. |
| v5 database authentication (T-9) | A MAC binds stored bytes to their column family and record ID. The store rejects a record with no MAC in v5, a rolled-back key pointer, and unknown suite IDs. Historical key versions remain readable after key rotation. | [StoredSecurityStateTest](../../src/test/kotlin/org/exploit/keeper/tests/db/StoredSecurityStateTest.kt). [SignedRecordBindingTest](../../src/test/kotlin/org/exploit/keeper/tests/db/SignedRecordBindingTest.kt). |
| Identity signature migration (T-9) | Keeper verifies legacy records, including signatures from retired identity keys, and authenticates each of them with a MAC in one transaction. An invalid signature rolls back the transaction, and the peer remains sealed. | [DatabaseMigrationTest](../../src/test/kotlin/org/exploit/keeper/tests/db/DatabaseMigrationTest.kt). |
| Binary record parsing (T-9) | Signed payloads, record-bound secrets, typed keys, DKG commitments, and imported keys preserve their security metadata across canonical round trips. Generated malformed inputs stop with the documented controlled error. Parsing checks input bounds, canonical UTF-8 encoding, and trailing bytes, including truncated commitment inputs. | [SecuritySerializationProperties]. [SecurityBinaryParserFuzzTest] |
| Unseal share custody at init | Init with `pgp` returns only OpenPGP messages, one per custodian in request order, and GnuPG 2.2 decrypts the shares that then unseal the keeper. A key count different from the Shamir share count, a repeated custodian, secret keys, entries with several keys, and keys without a usable encryption subkey (expired, revoked, sign-only, or RSA under 3072 bits) are rejected before a key is created; the node remains uninitialized. Providers without shares reject `pgp` before initializing. | [PgpSealInitTests]. [ShamirKeysProviderPgpTest](../../src/test/kotlin/org/exploit/keeper/tests/seal/ShamirKeysProviderPgpTest.kt). [PgpTest](../../src/test/kotlin/org/exploit/keeper/tests/seal/PgpTest.kt). [SealProviderInitOptionsTest](../../src/test/kotlin/org/exploit/keeper/tests/seal/SealProviderInitOptionsTest.kt) |

### Output integrity

| Mutation | Verified behavior | Evidence |
| --- | --- | --- |
| Signature or intent substitution (T-5, T-17 boundary) | Modified signature, wrong payload, signature from another key, policy-rejected typed payload, invalid encoding, and incompatible scheme, curve, payload, or tweak combinations are rejected. | [SignatureTests]: `verifyTamperedSignatureReturnsFalse`, `verifyWrongPayloadReturnsFalse`, `verifyInvalidSignatureBase64Fails`. [AuthorityPolicyTests]: `verifyReturnsFalseEvenWhenTypedPayloadIsRejectedByPolicy`, `verifyReturnsFalseWhenUsingSignatureFromAnotherKey` |
| ML-DSA signature component mutation | Commitment, `z`, hint, and message mutations are rejected for threshold and mono ML-DSA-44, ML-DSA-65, and ML-DSA-87 outputs. | [SignatureTests]: `testThresholdMLDSA44Signature`, `testThresholdMLDSA65Signature`, `testThresholdMLDSA87Signature`, `monoMLDSA44SignsAndVerifies`, `monoMLDSA65SignsAndVerifies`, `monoMLDSA87SignsAndVerifies` |

### Operational controls

| Operational event | Verified behavior | Evidence |
| --- | --- | --- |
| Invalid TLS identity rotation | A mismatched PEM key/certificate update retains the last known good identity. | [ProductionTransportSecurityTests]: `publicPemRotationRetainsLastKnownGoodIdentityWhileFilesMismatch` |
| Signing key set rotation or refresh failure | Rotation accepts the new key and removes the retired key. Failed refresh retains the last known good set for at most `jwks-max-age`. After that, every token from the issuer is rejected until a refresh succeeds. | [ProductionTransportSecurityTests]: `jwksRotationAcceptsNewSigningKeyWithoutRestart`, `failedJwksRefreshKeepsLastKnownGoodKeys`; [JwksCacheTest] |
| Optional-module isolation | Development authentication, dry run, failure injection, and recovery modules are present in the integration artifact and absent from the production test artifact. | `./gradlew artifactIsolationTest` |
| Random generator failure (T-19) | Fixed-vector checks exercise HMAC-DRBG instantiation, reseeding, and generation. The tests cover required source reads, a retry after a temporary outage, and process-lifetime failure after a health error or periodic test failure. | [RngStartupCheckTest](../../src/test/kotlin/org/exploit/keeper/tests/startup/RngStartupCheckTest.kt), [HmacDrbgRandomTest](../../src/test/kotlin/org/exploit/keeper/tests/entropy/HmacDrbgRandomTest.kt), [PeriodicDrbgCheckTest](../../src/test/kotlin/org/exploit/keeper/tests/entropy/PeriodicDrbgCheckTest.kt) |
| Accidental bypass of build boundaries (T-21) | Build verification rejects missing or conflicting providers and calls to protected operations by unauthorized classes. The registry ignores extra classpath descriptors and `ServiceLoader` entries. | [SecurityVerifierTest](../../src/test/java/org/exploit/keeper/tests/build/SecurityVerifierTest.java), [ServiceRegistryTest](../../src/test/kotlin/org/exploit/keeper/tests/di/ServiceRegistryTest.kt) |
| Release evidence | Module tests, artifact isolation, container builds, functional suites, and production transport tests execute as one release gate. | `./gradlew releaseGate` |

### Exact protocol vector catalog

#### Shared signing-package boundary

Each vector runs independently against FROST, GG20, and threshold ML-DSA.

| Vector | Expected contract |
| --- | --- |
| `OMIT_LOCAL_PARTICIPANT` | `NOT_PARTICIPANT` |
| `DUPLICATE_PARTICIPANT` | `INVALID_REQUEST_BODY` |
| `UNDERSIZED_PARTICIPANT_SET` | `INVALID_REQUEST_BODY` |
| `OUT_OF_RANGE_PARTICIPANT` | `INVALID_REQUEST_BODY` |
| `REPLAY_SESSION_ID` | `SESSION_ALREADY_EXISTS` |
| `CONCURRENT_REPLAY_SESSION_ID` | Exactly one of eight simultaneous creators succeeds. Seven receive `SESSION_ALREADY_EXISTS`. |

#### FROST transcript

| Vectors | Security property | Expected contract |
| --- | --- | --- |
| `TAMPER_PROOF_POINT`, `TAMPER_PROOF_SCALAR` | Proof of possession binds the contribution to the participant public share and additional context. | Failure attributed to the remote peer. |
| `TRUNCATE_COMMITMENT_POINT` | Malformed point encoding does not enter protocol state. | `IllegalArgumentException` |
| `MISMATCH_COMMITMENT_INDEX`, `DUPLICATE_COMMITMENT` | Commitment identity is exact and unique. | Failure attributed to the remote peer. |
| `OMIT_PARTICIPANT_COMMITMENT` | The commitment set must equal the signer set. | `IllegalStateException` |
| `EQUIVOCATE_RECIPIENT_COMMITMENT` | A signer accepts a list only with its own unchanged commitment. | `IllegalStateException` |
| `EQUIVOCATE_SENDER_COMMITMENT` | Each signer verifies every proof in the shared list. | Failure attributed to the sender of the invalid commitment. |
| `REPLAY_COMMITMENT_CONTEXT` | A commitment cannot be replayed under different additional context. | Failure attributed to the remote peer. |
| `TAMPER_NONCE_COMMITMENT` | Proof of possession binds the nonce commitments. | Failure attributed to the remote peer. |
| `TAMPER_SIGNATURE_SHARE` | The partial signature must verify against its nonce commitment and public share. | Failure attributed to the remote peer. |
| `DUPLICATE_SIGNATURE_SHARE`, `REUSE_NONCE_STATE` | Signature shares are unique and local signing nonces are one-shot. | `IllegalStateException` |

#### GG20 MtA and proofs

Every negative below produces `IdentifiableAbortException` attributed to the
initiating peer.

| Boundary | Vectors |
| --- | --- |
| Paillier modulus | `SMALL_COMPOSITE_MODULUS`, `EVEN_MODULUS`, `OVERSIZED_MODULUS` |
| Paillier generator | `INVALID_GENERATOR` |
| Ciphertext domain | `ZERO_CIPHERTEXT`, `NON_COPRIME_CIPHERTEXT`, `OUT_OF_RANGE_CIPHERTEXT` |
| Nonce commitment | `FOREIGN_NONCE_COMMITMENT`, `INVALID_NONCE_COMMITMENT_POINT`, `ZERO_COMMITMENT_PROOF_RESPONSE` |
| Range proof | `TAMPER_RANGE_PROOF`, `EMPTY_RANGE_PROOF_ELEMENT`, `ZERO_RANGE_PROOF_RESPONSE`, `OVERSIZED_RANGE_PROOF_RESPONSE` |
| Biprime proof | `TAMPER_BIPRIME_PROOF`, `NON_COPRIME_BIPRIME_W`, `TRUNCATE_BIPRIME_TRANSCRIPT`, `EMPTY_BIPRIME_TRANSCRIPT`, `OVERSIZED_BIPRIME_ROUNDS`, `FOREIGN_BIPRIME_MODULUS` |
| No-small-factor proof | `TAMPER_NO_SMALL_FACTOR_PROOF`, `EMPTY_NO_SMALL_FACTOR_ELEMENT`, `OVERSIZED_NO_SMALL_FACTOR_RESPONSE` |

#### GG20 rounds after MtA

Every negative below produces `IMPOSTER_FOUND` with the sending peer in `imposters`.

| Round | Vectors |
| --- | --- |
| Delta share and sigma commitment | `OFFLINE_INVALID_SIGMA_POINT`, `OFFLINE_TAMPERED_SIGMA_PROOF`, `OFFLINE_DELTA_OUT_OF_RANGE` |
| Gamma opening | `GAMMA_INVALID_POINT`, `GAMMA_TRUNCATED_POINT`, `GAMMA_FOREIGN_POINT`, `GAMMA_TAMPERED_OPENING`, `GAMMA_TAMPERED_PROOF` |
| Lambda point | `LAMBDA_MISSING_VALUE`, `LAMBDA_INVALID_VALUE_POINT`, `LAMBDA_TAMPERED_PROOF`, `LAMBDA_INVALID_PROOF_POINT` |
| Sigma point | `SIGMA_MISSING_VALUE`, `SIGMA_INVALID_VALUE_POINT`, `SIGMA_TAMPERED_PROOF`, `SIGMA_INVALID_PROOF_POINT` |

#### Threshold ML-DSA transcript

| Vectors | Security property | Expected contract |
| --- | --- | --- |
| `TAMPER_OWN_COMMITMENT`, `TAMPER_COMMITMENT_OPENING` | Commitment and reveal must match. | `SecurityException` |
| `TRUNCATE_COMMITMENT`, `DUPLICATE_ROUND1_PARTY`, `OMIT_ROUND1_PARTY`, `OUT_OF_RANGE_ROUND1_PARTY` | Round-1 encoding and participant set are exact. | `IllegalArgumentException` |
| `TRUNCATE_REVEAL`, `DUPLICATE_ROUND2_PARTY`, `OMIT_ROUND2_PARTY`, `OUT_OF_RANGE_ROUND2_PARTY` | Round-2 encoding and participant set are exact. | `IllegalArgumentException` |
| `REUSE_ROUND1_STATE` | Round-1 state is consumed after advancing. | `IllegalStateException` |
| `REUSE_ROUND2_STATE` | Round-2 state is consumed after producing a response. | Fails closed. The current dependency surfaces `NullPointerException`. |

After every negative FROST and ML-DSA transcript probe, the functional suite
produces and verifies a normal distributed signature with the same stored key.

[RFC 9591]: https://www.rfc-editor.org/rfc/rfc9591.html
[NCC Group Zcash FROST assessment]: https://www.nccgroup.com/media/m1yjijzn/_ncc_group_zcashfoundation_e008263_report_2023-10-20_v11-1.pdf
[BitForge GG18/GG20 finding]: https://www.fireblocks.com/blog/gg18-and-gg20-paillier-key-vulnerability-technical-report?cve=title
[CGGMP21 modulus-proof advisory]: https://github.com/LFDT-Lockness/cggmp21/security/advisories/GHSA-m95p-425x-x889
[CGGMP24 Pi-enc hardening]: https://github.com/LFDT-Lockness/cggmp21/commit/a1b7dc6c1e669789e2bfdff8e1bbfbf12cbe1057
[CGGMP24 aff-g hardening]: https://github.com/LFDT-Lockness/cggmp21/commit/fd81bb8cb70f0b04961c1771cfa31e571847694e
[Anvil Paillier proof tests]: https://github.com/exploit-org/anvil/tree/main/paillier/src/test/java/org/exploit/crypto/paillier/test
[Efficient Threshold ML-DSA]: https://inria.hal.science/hal-05442192v1/document
[NIST ACVP ML-DSA specification]: https://pages.nist.gov/ACVP/draft-celi-acvp-ml-dsa.html
[ArbitraryAuthorityConfigTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ArbitraryAuthorityConfigTests.kt
[AuthorityPolicyTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/AuthorityPolicyTests.kt
[X509AuthorityTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/X509AuthorityTests.kt
[JwtAuthorityTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/JwtAuthorityTests.kt
[JwtIssuanceTest]: https://github.com/tkeeper-org/tkeeper/blob/main/features/authority-jwt/src/test/kotlin/org/exploit/keeper/authority/jwt/JwtIssuanceTest.kt
[X509CertificateIssuanceTest]: https://github.com/tkeeper-org/tkeeper/blob/main/features/authority-x509/src/test/kotlin/org/exploit/keeper/authority/x509/X509CertificateIssuanceTest.kt
[X509SignatureResolverTest]: https://github.com/tkeeper-org/tkeeper/blob/main/features/authority-x509/src/test/kotlin/org/exploit/keeper/authority/x509/service/X509SignatureResolverTest.kt
[SshAuthorityTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/SshAuthorityTests.kt
[SshCertificateSubjectTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/SshCertificateSubjectTests.kt
[SshCertificateInputTest]: https://github.com/tkeeper-org/tkeeper/blob/main/edict/ssh/src/test/java/org/exploit/edict/format/ssh/SshCertificateInputTest.java
[SshCertificateComposerTest]: https://github.com/tkeeper-org/tkeeper/blob/main/features/authority-ssh/src/test/kotlin/org/exploit/keeper/authority/ssh/compose/SshCertificateComposerTest.kt
[CoordinatorDisabledTest]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/CoordinatorDisabledTest.kt
[DryRunTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/DryRunTests.kt
[FailureInjectionTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/FailureInjectionTests.kt
[RecoveryFailureInjectionTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/RecoveryFailureInjectionTests.kt
[FourEyeControlTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/FourEyeControlTests.kt
[InventoryIndexTest]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/InventoryIndexTest.kt
[InMemoryTemporaryMapConcurrencyTest]: https://github.com/tkeeper-org/tkeeper/blob/main/src/test/kotlin/org/exploit/keeper/tests/temporary/InMemoryTemporaryMapConcurrencyTest.kt
[KeyImportTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/KeyImportTests.kt
[KeyLifecycleTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/KeyLifecycleTests.kt
[LegacyStorageMigrationTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/LegacyStorageMigrationTests.kt
[PgpSealInitTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/PgpSealInitTests.kt
[LegacyStorageMixedStateTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/LegacyStorageMixedStateTests.kt
[LegacyStorageUntrustedRootTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/LegacyStorageUntrustedRootTests.kt
[MLDSAStateMachineFuzzTest]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-pqc/src/test/kotlin/org/exploit/keeper/platform/pqc/fuzz/MLDSAStateMachineFuzzTest.kt
[MLDSAStateMachineProperties]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-pqc/src/test/kotlin/org/exploit/keeper/platform/pqc/property/MLDSAStateMachineProperties.kt
[KeeperMLDSAProtocolStateFuzzTest]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-pqc/src/test/kotlin/org/exploit/keeper/platform/pqc/fuzz/KeeperMLDSAProtocolStateFuzzTest.kt
[ProductionTransportSecurityTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ProductionTransportSecurityTests.kt
[QuorumPromotionTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/QuorumPromotionTests.kt
[ProtocolStateMachineProperties]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/property/ProtocolStateMachineProperties.kt
[KeeperProtocolStateFuzzTest]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/fuzz/KeeperProtocolStateFuzzTest.kt
[SecurityBinaryParserFuzzTest]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/fuzz/SecurityBinaryParserFuzzTest.kt
[SecurityProtocolStateFuzzTest]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/fuzz/SecurityProtocolStateFuzzTest.kt
[SecuritySerializationProperties]: https://github.com/tkeeper-org/tkeeper/blob/main/platform-ecc/src/test/kotlin/org/exploit/keeper/platform/ecc/property/SecuritySerializationProperties.kt
[SignatureTests]: https://github.com/tkeeper-org/tkeeper/blob/main/integration-tests/functional/src/test/kotlin/org/exploit/test/functional/SignatureTests.kt
[ApproversTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ApproversTests.kt
[WebAuthnApproversTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/WebAuthnApproversTests.kt
[ApproverReferenceTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ApproverReferenceTests.kt
[ApproverProtocolFailureTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ApproverProtocolFailureTests.kt
[ApproverPromotionTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ApproverPromotionTests.kt
[FourEyeWebAuthnTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/FourEyeWebAuthnTests.kt
[ApprovalExpirationTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ApprovalExpirationTests.kt
[MandateTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/MandateTests.kt
[IdentityCatalogTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/IdentityCatalogTests.kt
[KeeperConfigurationTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/KeeperConfigurationTests.kt
[ImportRecoveryTests]: ../../integration-tests/functional/src/test/kotlin/org/exploit/test/functional/ImportRecoveryTests.kt
[ImportRecoveryTest]: ../../src/test/kotlin/org/exploit/keeper/tests/dealer/ImportRecoveryTest.kt
[JwksCacheTest]: ../../libs/qjwt/src/test/java/org/exploit/qjwt/jwks/JwksCacheTest.java
[JwtIssuersTest]: ../../src/test/kotlin/org/exploit/keeper/tests/auth/JwtIssuersTest.kt
[IssuerLimitHttpTest]: ../../src/test/kotlin/org/exploit/keeper/tests/http/IssuerLimitHttpTest.kt
[ForwardedActorLimitTest]: ../../src/test/kotlin/org/exploit/keeper/tests/http/ForwardedActorLimitTest.kt
