# Getting started

| You want to | Start with |
| --- | --- |
| Get Keeper and Hub running on Kubernetes | [`tkeeper.org/deploy`](https://tkeeper.org/deploy) |
| Customize the Kubernetes setup | [TKeeper Wizard](https://github.com/tkeeper-org/tkeeper-wizard) |
| Try the signing API on your machine without Kubernetes | [Local single node](local-single-node.md) |

## Deploy Keeper and Hub

[`tkeeper.org/deploy`](https://tkeeper.org/deploy) prepares an installation package for your existing Kubernetes cluster. Choose a test or production environment and your use case. For production, you also choose the setup, sign-in, and certificates. Your answers stay in the browser.

Extract the package, open a terminal in its folder and check the cluster:

```bash
bash commands.sh check
```

This command doesn't change the cluster. To install, run:

```bash
bash commands.sh install
```

If a step fails, fix the cause and run the same command to resume. For a test environment, use a disposable cluster and test keys only.

## Customize the setup

The [TKeeper Wizard](https://github.com/tkeeper-org/tkeeper-wizard) repository contains the Helm chart behind these packages. Use it directly to write your own values, connect your identity provider, or split peers between two organizations.

| Setup | Quorum | Use when |
| --- | --- | --- |
| `solo` | 1 of 1 | One operator accepts that one peer stores the whole key |
| `cluster` | 2 of 3 | One organization runs peers on separate nodes |
| `federation` | 3 of 4 | Signing requires peers from two organizations |

Start from the [example values](https://github.com/tkeeper-org/tkeeper-wizard/tree/main/charts/tkeeper/examples) and follow [Install and maintain TKeeper](https://github.com/tkeeper-org/tkeeper-wizard/blob/main/docs/kubernetes.md).

## Choose your image

| Use case | Image | Chart `edition` |
| --- | --- | --- |
| [AI agents: access tokens, SSH access, payments](../use-cases/for-ai.md) | `quay.io/tkeeper/keeper-ai` | `ai` |
| [Digital asset transactions](../use-cases/for-digital-assets.md) | `quay.io/tkeeper/keeper-digital-assets` | `digital-assets` |
| Agents that move digital assets | `quay.io/tkeeper/keeper-agentic-finance` | `agentic-finance` |
| [X.509 and OpenSSH certificates](../use-cases/for-pki.md) | `quay.io/tkeeper/keeper-pki` | `pki` |

The deploy page and the chart select the image for you. The chart cannot change the edition of an installed release, so choose `agentic-finance` if you need both agent payments and digital assets. See [Container images](../deployment/images.md) for included features, tags, and signature checks.

## Next steps

- Write [your first policy](../edict/getting-started.md) and attach it to a key as an [authority](../signing-and-authorities/authorities.md).
- Compare `mono` and `threshold` keys in [Quorum modes](../security-model/quorum-modes.md).
- Grant callers only the [permissions](../api-reference/permissions.md) they need.
- Before using real keys, complete the [Production checklist](../deployment/production-checklist.md).
