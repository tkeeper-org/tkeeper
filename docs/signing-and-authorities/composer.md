# Composer

`POST /v3/commands/compose` accepts the same `Sign` request as `/v3/commands/sign` and requires `tkeeper.key.{keyId}.sign`. TKeeper checks the key's authority, policy, and required approvals, signs the command, and returns the result listed below for its type.

| Command type | Compose result |
| --- | --- |
| `evm.transaction` | `SignedEvmTransaction`: signed hex and transaction hash |
| `tron.transaction` | `SignedTronTransaction`: signed JSON and transaction hash |
| `xrp.transaction` | `SignedXrpTransaction`: signed hex and transaction hash |
| `solana.transaction` | `SignedSolanaTransaction`: signed Base64, `complete`, and hash when complete |
| `xlm.transaction` | `SignedXlmTransaction`: signed Base64 envelope and network-bound hash |
| `ssh.certificate` | `SignedSshCertificate`: OpenSSH certificate line for a `-cert.pub` file |
| `ap2.mandate`, `mcintent.mandate` | `PaymentCredential`: signed credential layer |
| `jwt.claims` | `SignedJwt`: compact signed token |
| Other types, including `bitcoin.transaction` | `ThresholdSignature`: raw signature, as with `/sign` |

The result also includes `generation` and `imposters`. Composition does not broadcast a transaction, submit a credential to a merchant, or present a token to a service.

## SDK example

Build an unsigned EVM transaction first. Its serialized bytes go in `message64` as Base64:

```java
var command = Command.of(authorityId, new UnsignedEvmTransaction(message64));
var result = client.signature().compose(
        Sign.of(keyId, command), SignedEvmTransaction.class);
String rawTransaction = result.rawTransaction();
String transactionHash = result.transactionHash();
```

Use `signature().compose(request)` for an untyped JSON result, or pass the expected result class. `signature().sign(request)` still returns only the raw signature.

See the [digital asset authorities](../digital-assets/README.md) and [agentic payments](../ai/agentic-payments/README.md) for input formats, policies, and result limits.
