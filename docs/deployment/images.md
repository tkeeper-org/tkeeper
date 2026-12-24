# Container images

TKeeper publishes one Keeper image per use case on [`quay.io/tkeeper`](https://quay.io/organization/tkeeper/). Every tag covers `linux/amd64` and `linux/arm64`.

## Choose an image

| Use case | Image | Signs | Included features |
| --- | --- | --- | --- |
| AI agents | `quay.io/tkeeper/keeper-ai` | Agent actions, [JWT access tokens](../signing-and-authorities/jwt.md), [OpenSSH user certificates](../pki/ssh.md), AP2 and Mastercard Verifiable Intent payments | `agentic-payments`, `jwt`, `mandate`, `ssh` |
| Digital assets | `quay.io/tkeeper/keeper-digital-assets` | Bitcoin, EVM, Tron, XRP, Solana, and Stellar transactions | `digital-assets`, `mandate` |
| Agents that move digital assets | `quay.io/tkeeper/keeper-agentic-finance` | Everything in `keeper-ai` and `keeper-digital-assets` | `agentic-payments`, `digital-assets`, `jwt`, `mandate`, `ssh` |
| Certificates | `quay.io/tkeeper/keeper-pki` | [X.509](../pki/x509.md) and [OpenSSH user](../pki/ssh.md) certificates | `mandate`, `ssh`, `x509` |

All four images include the `ecc` and `pqc` platforms and [custom typed commands](../signing-and-authorities/arbitrary-and-typed.md). Run the same image on every peer in a cluster.

No published image includes `seal-aws`, `seal-gcloud`, `dry-run`, or `auth-dev`. [Build from source](build-and-features.md) if you need one of these features.

## Supporting images

| Image | Use |
| --- | --- |
| `quay.io/tkeeper/hub` | [TKeeper Hub](https://tkeeper.org/hub) backend: approvals, policies, REST, and MCP clients |
| `quay.io/tkeeper/hub-frontend` | Hub web interface |
| `quay.io/tkeeper/keeper-recovery` | [Share recovery](backup-and-recovery.md#share-recovery-mode) only. Replace it with the regular image after the repair. |

Hub has its own version numbers. The [Helm chart](https://github.com/tkeeper-org/tkeeper-wizard) selects compatible Keeper and Hub versions and pins them by digest.

## Tags

| Tag | Points to |
| --- | --- |
| `5.1.0` | One release. It is never overwritten. |
| `5.1` | Newest 5.1 patch |
| `latest` | Newest release |
| `X.Y.Z-rc.N` | Release candidate for testing |

In production, pin the digest:

```bash
docker buildx imagetools inspect quay.io/tkeeper/keeper-ai:5.1.0
```

Use the top-level `Digest` value as `quay.io/tkeeper/keeper-ai@sha256:...`. It covers both architectures.

## Verify an image

The release workflow signs each Keeper image and attaches SLSA build provenance. Verify the signature with Cosign 3 or newer:

```bash
cosign verify \
  --certificate-identity https://github.com/tkeeper-org/tkeeper/.github/workflows/release.yml@refs/tags/v5.1.0 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  quay.io/tkeeper/keeper-ai:5.1.0
```

For another release, change the version in both the identity and the image tag. Cosign 2 can report `no signatures found` because it does not read this signature format.
