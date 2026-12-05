# Crypto platforms

Select `ecc` or `pqc` when building TKeeper to include the algorithms your keys need. Features such as transaction authorities may also require a platform.

Read:

- [Platforms](platforms.md)
- [ECC](ecc.md)
- [PQC ML-DSA](pqc-mldsa.md)
- [ECIES](ecies.md)

## Quick choice

| Need | Platform |
| --- | --- |
| EVM, Bitcoin, ECIES, ECDSA, FROST | `ecc` |
| ML-DSA-44/65/87 identities | `pqc` |
| X.509 with ECDSA or Ed25519 issuers | `ecc` |
| X.509 with ML-DSA issuers | `pqc` |
| Everything | `all` |

A deployable artifact needs at least one platform.
