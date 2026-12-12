# Clustering

In threshold mode, each peer runs its own TKeeper instance. A coordinator can start a session, but the peers still validate the same intent before contributing.

## Cluster invariants

Every peer must agree on:

- `threshold`
- `total`
- peer ids
- internal peer URLs
- internal authentication trust
- mTLS certificate-to-peer SPKI bindings, when enabled
- selected seal provider behavior
- artifact feature and platform set

Each peer has its own local database and seal state.

## Peer ids

Peer ids start at `1`.

Each peer is initialized once with its own `peerId` and the same `threshold` and `total` as the rest of the cluster.

Example for a `2-of-3` cluster:

| Node | `peerId` | `threshold` | `total` |
| --- | --- | --- | --- |
| keeper-1 | `1` | `2` | `3` |
| keeper-2 | `2` | `2` | `3` |
| keeper-3 | `3` | `2` | `3` |

## Public and internal APIs

TKeeper exposes two network surfaces:

| API | Used by | Boundary |
| --- | --- | --- |
| Public API | clients and operators | external auth and permissions |
| Internal API | TKeeper peers | cluster-only peer authentication |

Keep the internal API private to the cluster. Do not expose it as a public service.

Keeper starts the internal API when the stored quorum is threshold or when peers are configured. Configure outbound peer TLS for JWT deployments with peers, including a mono Keeper prepared for quorum promotion. JWT authentication requires HTTPS on the public API.

## Coordinator

Coordinator-enabled nodes accept signing, composition, and DKG requests that start sessions. A non-coordinator returns `NOT_COORDINATOR` for both `/v3/commands/sign` and `/v3/commands/compose` before policy evaluation. It can still participate in threshold sessions started by another peer.

Turn off coordinator endpoints on a peer:

```text
KEEPER_COORDINATOR_ENABLED=false
```

or:

```bash
-Dkeeper.coordinator.enabled=false
```

## Failure model

A threshold operation can fail when:

- a peer is sealed or unreachable
- an internal certificate or trust setting is incorrect
- peers disagree on the active key generation
- a session times out
- an interrupted lifecycle operation leaves inconsistent state

Use [Troubleshooting](../operations/troubleshooting.md) for operator symptoms.

## Upgrade discipline

Run the same release artifact, feature set, and platform set on every peer. Do not assume mixed-version protocol compatibility unless that exact upgrade path has been tested. Upgrade all peers and the SDK together.

On the first unseal of an existing database, v5 verifies every stored record
before the peer serves requests. The upgrade build must support the algorithms
that signed that database. A verification failure leaves the database unchanged
and the peer sealed. Keep a database snapshot and its seal dependencies before
the upgrade. The first unseal takes longer on large databases.

During a rollout:

- preserve enough healthy, unsealed peers for quorum
- avoid starting lifecycle or repair operations across a partially upgraded cluster
- verify internal API trust and protocol health before proceeding to the next peer
- keep a validated database backup and rollback decision for the target release

## Security notes

- one compromised peer should not be enough to authorize as the identity
- policy integrity becomes quorum-bound only if enough peers enforce the same policy state
- restrict lifecycle permissions separately. They can replace or destroy key state
- trusted-dealer import depends on trusting the dealer path
- threshold mode does not replace host, network, seal, or audit hardening
