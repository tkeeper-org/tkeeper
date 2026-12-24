# TKeeper docs

TKeeper checks permissions and policy before signing an action with a key. The [overview](overview/README.md) explains the model. To build an integration, choose a [use case](use-cases/README.md). To install Keeper and Hub, open [Getting Started](getting-started/README.md).

## Use cases

| Area | Workflow | Authority guides |
| --- | --- | --- |
| AI and agentic payments | [For AI](use-cases/for-ai.md) | [Agent APIs, AP2, MC Intent](ai/README.md) |
| Digital assets | [For Digital Assets](use-cases/for-digital-assets.md) | [Bitcoin, EVM, Tron, XRP, Solana, XLM](digital-assets/README.md) |
| PKI | [For PKI](use-cases/for-pki.md) | [X.509, OpenSSH](pki/README.md) |
| Other activities | [For Other Activities](use-cases/for-other-activities.md) | [Typed authorities](signing-and-authorities/arbitrary-and-typed.md) |

## Write a policy

The [Edict language guide](edict/README.md) covers syntax, input schemas, exact numbers, collections, functions, and approval rules. Start with [Your first policy](edict/getting-started.md), then use the native intent guide for the transaction or credential you sign.

## Build an integration

- [Signing and Authorities](signing-and-authorities/README.md): commands, policies, approvals, composition
- [Cryptographic Identities](key-management/README.md): create, import, rotate, refresh
- [Crypto Platforms](crypto-platforms/README.md): supported algorithms and platforms
- [API Reference](api-reference/README.md) covers the HTTP API, SDK, permissions, and errors

## Run Keeper

- [Getting Started](getting-started/README.md)
- [Container Images](deployment/images.md)
- [Deployment](deployment/README.md)
- [Security Model](security-model/README.md)
- [Operations](operations/README.md)
