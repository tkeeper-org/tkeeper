# ECC

The `ecc` platform provides:

- `SECP256K1`
- `P256`
- `ED25519`
- ECDSA signing for Secp256k1, P-256
- FROST signing for all curves
- Schnorr, BIP-340, and Taproot signing for Secp256k1
- deterministic ECC key derivation

Features that require `ecc`:

- Bitcoin, EVM, Tron, XRP, Solana, and XLM (`digital-assets`)
- AP2 and MC VI (`agentic-payments`)
- JWT access tokens (`jwt`)
- OpenSSH user certificates (`ssh`)

`x509` uses ECDSA and Ed25519 issuer keys from this platform.

Build example:

```bash
./gradlew shadowJar -Pkeeper.features=evm -Pkeeper.platforms=ecc
```
