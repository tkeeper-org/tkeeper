# Architecture

The public API accepts client requests. The internal API exchanges threshold protocol messages between peers. Each node has its own database and seal provider. Features and cryptographic platforms are selected when building the artifact.

## Main path

```text
Client
  -> public API
  -> authentication and permissions
  -> command validation and decoding
  -> authority and key policy checks
  -> audit gate
  -> key/session manager
  -> mono or threshold cryptographic operation
  -> proof/result
```

For threshold operations, the coordinator starts the session, but peers validate the same operation before contributing.

## Runtime parts

| Part | Responsibility |
| --- | --- |
| Public API | External HTTP API for clients and operators |
| Internal API | Peer-to-peer protocol calls inside a cluster |
| Auth layer | Client authentication, internal peer authentication, permission checks |
| Authority layer | Converts command data into governed intent and policy checks |
| Key lifecycle | DKG, import, refresh, rotate, destroy, generation tracking |
| Operation coordination | Runs signing, key generation, destruction, and other operations across the required peers |
| Audit layer | Records security-relevant decisions and can block operations if required sinks fail |
| Storage | Local key share state, metadata, authorities, audit state, and side data |

Approvers, WebAuthn enrollment, configuration discovery, and the permitted identity
catalog are core APIs. Registry writes require every current member. Ordinary threshold
signing still requires only its configured quorum. Registered references resolve from
each peer's local copy of the registry.

## Features

Features add command types, endpoints, or seal providers:

| Feature | Adds |
| --- | --- |
| `digital-assets:evm` | EVM transaction intent support |
| `digital-assets:bitcoin` | Bitcoin transaction intent support |
| `digital-assets:tron` | Tron transaction intent and composition |
| `digital-assets:xrp` | XRP transaction intent and composition |
| `digital-assets:solana` | Solana transaction intent and composition |
| `agentic-payments` | AP2 and MC VI mandate signing and composition |
| `x509` | Certificate issuance intent support |
| `jwt` | JWT signing and composition |
| `ssh` | OpenSSH user certificate intent and composition |
| `seal-aws` | AWS KMS seal provider |
| `seal-gcloud` | Google KMS seal provider |

If a feature is not included in the artifact, its endpoints or command types are unavailable.

## Platforms

Platforms supply cryptographic algorithms and are selected separately from features.

| Platform | Adds |
| --- | --- |
| `ecc` | `SECP256K1`, `P256`, `ED25519`, ECC signing protocols, and ECC key derivation |
| `pqc` | `MLDSA44`, `MLDSA65`, `MLDSA87`, ML-DSA DKG, ML-DSA signing |

Features that depend on a platform require that platform explicitly. Digital assets, agentic payments, JWT, and X.509 with ECC issuers require `ecc`.

## Mono and threshold

| Mode | Crypto control point | Operational meaning |
| --- | --- | --- |
| `mono` | One local node | Same policy controls, no distributed key custody |
| `threshold` | Quorum of peers | Key use requires enough peers to accept and participate |

In threshold mode, fewer than `t` peers cannot sign alone. Peers need matching authority and policy state to enforce the same rules, and enough healthy peers to complete an operation.

## Integration boundary

The executing system must verify the expected key, signature, and command before acting. It must also enforce the action's expiry and replay rules. If the same action can run through an API that skips verification, TKeeper cannot enforce policy on that path.
