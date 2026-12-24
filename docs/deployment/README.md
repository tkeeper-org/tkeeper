# Deployment

Choose a [published image](images.md) or build an artifact with the features and algorithms you need, then initialize each node in mono or threshold mode. Configure authentication, TLS, sealing, and audit before accepting signing traffic.

To install Keeper and Hub on Kubernetes, use [`tkeeper.org/deploy`](https://tkeeper.org/deploy) or the [TKeeper Wizard](https://github.com/tkeeper-org/tkeeper-wizard) Helm chart.

Read:

- [Container Images](images.md)
- [Build and Features](build-and-features.md)
- [Configuration](configuration.md)
- [Initialization and Unseal](initialization-and-unseal.md)
- [Sealing and Unsealing](sealing-unsealing.md)
- [Clustering](clustering.md)
- [Backup and Recovery](backup-and-recovery.md)
- [Control-plane clients](control-plane-ui.md)
- [Production Checklist](production-checklist.md)

## Deployment shapes

| Shape | Use when | Key boundary |
| --- | --- | --- |
| Local mono | Development and demos | One local key identity |
| Production mono | Lower-impact workflows that accept single-node compromise | One node holds full key authority |
| Threshold cluster | High-risk workflows | Quorum of peers must authorize and participate |

Both modes use the same public API. Mono stores a full key on one host. Threshold splits it across peers.

## Production defaults

For production:

- use the image for your use case, or build only required features
- include recovery only in temporary maintenance artifacts and replace them after repair
- include every required platform explicitly
- use a production authenticator
- keep the internal API private to the cluster
- restrict public API access through network policy and rate limits
- configure audit sinks before relying on compliance evidence
- keep lifecycle/import/destroy permissions separate from signing
- use threshold mode for identities with real financial, security, or compliance consequences

Do not deploy the integration image. It includes test-only failure-injection controls.
