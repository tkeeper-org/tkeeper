# PQC ML-DSA

The `pqc` platform provides:

- `MLDSA44`
- `MLDSA65`
- `MLDSA87`
- mono ML-DSA key generation and signing
- threshold ML-DSA DKG
- threshold ML-DSA signing
- trusted-dealer import
- quorum promotion

Build example:

```bash
./gradlew shadowJar -Pkeeper.platforms=pqc
```

## Authority model

Use `MLDSA` as the signature scheme. Attach authorities and submit commands as described in [Signing](../signing-and-authorities/signing.md). Authority policy and approval requirements also apply to ML-DSA keys.

ML-DSA keys can issue X.509 certificates through the `x509` feature. See [X.509 signature algorithms](../pki/x509.md#signature-algorithms).

## Threshold protocol

Threshold signing follows the three-round construction in
[Efficient Threshold ML-DSA](https://inria.hal.science/hal-05442192v1/document):
parties first commit to their sampled values. After the commitments are fixed,
they reveal those values. The challenge binds the aggregate commitment and message,
and each party produces its rejection-sampled response. The combiner applies the ML-DSA norm
and hint bounds and verifies the final standard ML-DSA signature before release.

TKeeper binds each attempt to the configured signers and their stored aggregate public key.
The attempt covers the exact message, and its signing state cannot be reused.
Test coverage and its limits are listed in
[Security Assurance](../security-model/security-assurance.md).

## Signing availability

Rejection sampling can stop a threshold ML-DSA signing attempt even when peers follow the protocol. TKeeper retries with fresh session state up to:

```text
keeper.session.mldsa.max-rounds
```

The default is `12`.

If the cap is exhausted, TKeeper returns:

```text
SESSION_MAX_ROUNDS_EXCEEDED
```

Treat this as an availability outcome first. It is not automatic evidence that a peer is corrupt.

## Latency planning

Increasing `keeper.session.mldsa.max-rounds` increases the chance of success but also increases worst-case latency and resource use.

For production:

- keep the cap bounded
- set end-to-end request deadlines
- monitor retry counts and latency
- alert on repeated exhaustion

## Refresh and rotate

ML-DSA refresh advances the generation while carrying each peer's existing share and public key forward unchanged. It does not replace shares or refresh cryptographic material.

Use rotate or a new DKG when new ML-DSA material is required.

## Import and promotion

Use [Trusted Dealer Import](../key-management/trusted-dealer-import.md) to bring in an existing key, or [Quorum Promotion](../key-management/quorum-promotion.md) to move a mono deployment to threshold custody. Both preserve the public key. Copies of the original full key remain usable. Rotate when prior exposure is unacceptable.
