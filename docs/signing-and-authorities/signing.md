# Signing

`POST /v3/commands/sign` returns a signature for a command accepted by the key's authority. Signing also requires caller permission and any configured approvals, audit, lifecycle, and quorum checks.

## Endpoints

```http
POST /v3/commands/sign
POST /v3/signatures/verify
POST /v3/commands/compose
```

Required permissions:

```text
tkeeper.key.{keyId}.sign
tkeeper.key.{keyId}.verify
```

## Signing flow

```text
command
-> authority match
-> command validation and decoding
-> policy and key controls
-> audit gate
-> mono or threshold signing
-> signature proof
```

For `arbitrary`, TKeeper signs bytes after checking the key identity allows `arbitrary`.

For a governed command, TKeeper validates its fields and decodes any native transaction using the selected authority. It then evaluates the authority policy against the command and its effects. It signs for `ALLOW`, or after every requirement from `REQUIRES_APPROVAL` is satisfied.

## Quorum modes

| Mode | Behavior |
| --- | --- |
| `mono` | signs locally with full key material after controls pass |
| `threshold` | coordinator starts a threshold protocol. Private key is not reconstructed |

Threshold signing protocols:

| Scheme | Threshold protocol |
| --- | --- |
| `ECDSA` | GG20 |
| `EdDSA` | FROST |
| `SCHNORR` | FROST |
| `BIP340` | FROST |
| `TAPROOT` | FROST |
| `MLDSA` | threshold ML-DSA |

## Commands

Arbitrary command:

```json
{
  "keyId": "demo-identity",
  "command": {
    "type": "arbitrary",
    "authorityId": "arbitrary",
    "artifact": {
      "scheme": "ECDSA",
      "hash": "SHA256",
      "data64": "aGVsbG8="
    }
  }
}
```

Typed command:

```json
{
  "keyId": "deployment-signing",
  "command": {
    "type": "custom",
    "authorityId": "production-deployment",
    "artifact": {
      "scheme": "ECDSA",
      "hash": "SHA256",
      "typed": {
        "action": "deploy",
        "service": "billing-api",
        "environment": "production",
        "releaseVersion": "3.0.0",
        "sequence": 10000000000000000001,
        "riskScore": 0.20,
        "roles": ["release-manager", "production"],
        "sourceIp": "10.20.4.17",
        "requestedAt": "2030-01-02T03:04:05Z",
        "expiresAt": "2030-01-02T03:09:05Z",
        "changeProof": "AQIDBA=="
      }
    }
  }
}
```

See the [typed authority example](arbitrary-and-typed.md#typed-json) for the matching schema, payload, effects, and policy. [Digital assets](../digital-assets/README.md), [agentic payments](../ai/agentic-payments/README.md), and [X.509](../pki/x509.md) have their own authority guides.
For `custom`, Keeper canonicalizes the parsed `artifact.typed` object before hashing and signing. Follow the [typed JSON signing byte rules](arbitrary-and-typed.md#signing-bytes) when verifying the signature.

## Schemes and algorithms

| Scheme | Mono | Threshold | Algorithms |
| --- | --- | --- | --- |
| `ECDSA` | local ECDSA | GG20 | `SECP256K1`, `P256` |
| `SCHNORR` | not supported | FROST | `SECP256K1`, `P256` |
| `BIP340` | local BIP340 | FROST | `SECP256K1` |
| `TAPROOT` | local Taproot key-path | FROST | `SECP256K1` |
| `EdDSA` | local EdDSA | FROST | `ED25519` |
| `MLDSA` | local ML-DSA | threshold ML-DSA | `MLDSA44`, `MLDSA65`, `MLDSA87` |

Hash methods:

| Hash | Meaning |
| --- | --- |
| `NONE` | sign bytes as-is |
| `SHA256` | hash before signing |
| `SHA512` | hash before signing |
| `KECCAK256` | hash before signing |

The scheme and hash belong in the command artifact. The top-level sign request has no `hash` or `algorithm` field.

## Response

```json
{
  "type": "ECDSA",
  "signature64": "...",
  "generation": 1,
  "imposters": []
}
```

`imposters` identifies peers only for threshold protocols. Mono signatures return an empty list.

Use [Composer](composer.md) to turn supported signatures into signed transactions or payment credentials. Other command types return the raw signature result.

Verify response:

```json
{ "valid": true }
```

`generation` is optional on verify. If omitted, TKeeper uses the active generation.

Verify checks the signature against the supplied `type` and `artifact`. It validates the material format and uses the type's signing encoding, but does not take `authorityId`, load an authority, or evaluate policy. Supported material can be verified even if the key's current policy would reject it for signing. `valid: true` confirms the signature and material match. It does not establish current authorization.

Oversized or overly complex EVM transactions, Bitcoin transaction histories,
`custom` JSON objects, and X.509 certificate bodies can return `INVALID_AUTHORITY_ARTIFACT`.

```json
{
  "keyId": "payments-key",
  "generation": 1,
  "command": {
    "type": "custom",
    "artifact": {
      "scheme": "ECDSA",
      "hash": "SHA256",
      "typed": {
        "amount": 100,
        "currency": "USD"
      }
    }
  },
  "signature64": "..."
}
```

## ML-DSA availability

Threshold ML-DSA uses probabilistic rejection sampling. A complete attempt can stop even when peers follow the protocol. TKeeper retries with fresh session state up to:

```text
keeper.session.mldsa.max-rounds
```

The default is `12`. Exhaustion returns `SESSION_MAX_ROUNDS_EXCEEDED`. Treat it as availability first, not proof of corruption.

## Downstream verification

Before executing the action, the receiving system must check:

- expected key identity or public key
- canonical command and every field that changes the effect
- generation and tweak context required by the integration
- environment or domain separation between test and production
- nonce, expiry, sequence, or idempotency where replay matters

If context is enforced outside the signed payload, the verifier must reject mismatches before execution. For `arbitrary`, TKeeper governs only the supplied bytes. It cannot infer omitted business context.

## Common failures

### Verify returns false

Check that the command type and artifact, `tweak`, `generation`, and `signature64` match the signed material. `authorityId` is signing policy context and is not part of Verify. For arbitrary commands, also check `hash` and `scheme` inside the command artifact.

### Authority rejects the command

`AUTHORITY_VIOLATION` means the command selected an authority that is not attached to the key. `INVALID_AUTHORITY_ARTIFACT` means the command structure does not match the selected authority or its feature is absent. `POLICY_VIOLATION` means the command was valid but policy returned `DENY`.

### No manager for scheme and algorithm

The key algorithm or quorum mode does not support the requested signature scheme.
