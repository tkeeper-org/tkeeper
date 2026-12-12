# Asset Inventory

Asset inventory lists keys, active generations, authorities, owners, destruction state, and integrity status.

Endpoints:

```http
GET /v3/inventory
GET /v3/inventory/{keyId}
GET /v3/inventory/{keyId}/generations
```

`/v3/inventory/{keyId}` returns the current generation of one key. `/v3/inventory/{keyId}/generations` pages through all generations of that key, including older ones, and accepts `assetOwner`, `lastSeen` and `limit`.

Query params for `/v3/inventory`:

| Param | Meaning |
| --- | --- |
| `logicalId` | filter by key id |
| `assetOwner` | filter by owner |
| `lastSeen` | cursor |
| `limit` | max 200 |

Required permission:

```text
tkeeper.compliance.inventory
```

Example:

```bash
curl \
  -H 'X-DEV-TOKEN: dev-token' \
  'http://localhost:8080/v3/inventory/deployment-signing/generations?assetOwner=customer-42'
```

Response shape:

```json
{
  "inventory": {
    "generatedAt": 1760000000000,
    "peerId": 1,
    "threshold": 2,
    "totalPeers": 3,
    "items": [
      {
        "logicalId": "deployment-signing",
        "status": "ACTIVE",
        "currentGeneration": 1,
        "authorities": [
          {
            "id": "production-deployment",
            "oci": "oci://registry.example/edict/authorities/production-deployment@sha256:..."
          }
        ],
        "algorithm": "SECP256K1",
        "createdAt": 1760000000000,
        "updatedAt": 1760000000000,
        "policy": null,
        "hasActiveKey": true,
        "lastPendingGeneration": null,
        "assetOwner": "customer-42",
        "tampered": false
      }
    ]
  },
  "nextCursor": null,
  "hasMore": false
}
```

External [control-plane clients](../deployment/control-plane-ui.md) can call the inventory APIs with the same permissions.

`tampered = true` means local signed metadata failed integrity verification while inventory was being read.

Investigate `tampered = true` as a security incident. Stop relying on that node's inventory or key state until the cause is understood.

During reconciliation, compare this node's inventory with peer generations, audit history, and external ownership records.

## Common problems

### Inventory is empty

Check permissions first. Then check whether the key was created on this cluster and whether you are filtering by `assetOwner`, `logicalId`, or cursor.
