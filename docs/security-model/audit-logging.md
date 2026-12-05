# Audit logging

Audit logs are newline-delimited JSON records.

Keeper writes format `5`. Each line contains an `event` and its Base64
`mac`. The MAC covers the canonical event, including `formatVersion`,
`peerId`, and `macKeyVersion`. The current suite uses HMAC-SHA-256 with
HKDF-SHA-256.

When present, `event.bodyMac` contains the algorithm and Base64 MAC of the
original request body. It uses the same internal key version as the event
MAC.

Example line, formatted for readability:

```json
{
  "event": {
    "id": "01J9Y3J7F8H4B8N8H5M6Y2K3Q1",
    "peerId": 1,
    "macKeyVersion": 3,
    "formatVersion": 5,
    "timestamp": 1760000000000,
    "event": "keeper.sign",
    "auth": {
      "subject": "service:payments-api"
    },
    "context": {
      "sid": "sign-01J9Y3K2H7G9M5N4"
    },
    "request": {
      "method": "POST",
      "path": "/v2/keeper/sign",
      "remoteAddress": "10.0.12.44"
    },
    "crypto": {
      "algo": "ECDSA",
      "kid": "payments-hot",
      "generation": 2
    },
    "bodyMac": {
      "alg": "HMAC_SHA256",
      "value64": "xDHEwP/bE1uTGdCP8TQlv/RYk4GQdXJu1ZU1e0TNrEo="
    },
    "outcome": {
      "statusCode": 200
    },
    "approvers": [
      "Jq7P3Zx7T0Jmj5..."
    ],
    "policy": {
      "decision": "ALLOW",
      "matches": [
        {
          "id": "small-payment",
          "effect": "ALLOW"
        }
      ]
    },
    "imposters": [],
    "dead": []
  },
  "mac": "OVQaePxscXgH0JdiVxJIo/qlnmbANHuidlJqJ3SjGAE="
}
```

Some fields depend on the operation. `approvers` appears only for approved operations. `policy` appears when an Edict authority was evaluated. `imposters` and `dead` appear when a threshold protocol reports bad or unavailable peers.

`auth.subject` is the identity authenticated on the current HTTP hop. For a direct public request it is the external principal. For a protected peer request it is the keeper peer that signed the internal request, while optional `auth.actor` preserves the original external principal. Peer-only protocol rounds omit `actor`.

The `policy` object contains the evaluation `decision`, matched rules, and any `approvalRequirements`. `REQUIRES_APPROVAL` remains visible after proofs satisfy the requirements. A rejected challenge records the redacted groups in `outcome.approvals`.

Registry registration and metadata replacement add `context.approverRef` and
`context.metadataRevision` to successful audit events. These identify the changed credential
version and metadata revision. They do not record an approval vote. Metadata values are covered
by the request body digest and are not copied into the context. Authority approval requirements
can contain either inline keys or pinned refs, so collectors must retain both forms.

## Integrity boundary

Verify each line through its originating peer. Retain the peer's sealed key
store for as long as archived lines must remain verifiable.

Verification detects changes to individual events. Collectors track gaps,
duplicates, ordering, delivery, and retention separately.

## File sink

```hocon
keeper.audit {
  enabled = true
  timeout = 1s

  file {
    directory = "/var/lib/tkeeper/audit"
    extension = "ndjson"
    prefix = "audit"
    max-file-size-bytes = 67108864
    roll-every = 1d
    max-files = 10
    retention-days = 30
    gzip = false
    fsync = false
    ack-timeout = 500ms
    shutdown-timeout = 10s
  }
}
```

## Socket sink

```hocon
keeper.audit {
  enabled = true

  socket {
    host = "audit.local"
    port = 443
    connect-timeout = 2s
    read-timeout = 2s
    write-timeout = 2s
    ack-timeout = 1s
    shutdown-timeout = 10s
    tls {
      protocols = ["TLSv1.3", "TLSv1.2"]
      verify-hostname = true
      trust {
        mode = "system"
      }
    }
  }
}
```

The socket sink marks a line accepted after TKeeper writes and flushes it to the local socket stream. Acceptance confirms the local write, but not durable storage at the collector. TKeeper treats the sink as failed if the write exceeds `ack-timeout`.

Timeouts accept HOCON durations. Values without units mean milliseconds and are deprecated. The socket's former `connect-timeout-millis` and `read-timeout-millis` names are deprecated aliases. `connect-timeout` and `read-timeout` take precedence when both forms are present. `read-timeout = 0ms` disables the socket read timeout. Other socket and file audit timeouts must be positive. Socket connect/read limits must fit a 32-bit millisecond value.

## Verification

Send the complete line to the originating peer while it is unsealed. Keeper
selects the verifier from the fields in the line and the event format.

| Line | Format | Key used for verification |
| --- | --- | --- |
| `mac` | `event.formatVersion: 5` | Internal integrity key at `event.macKeyVersion`. |
| `signature` | No `formatVersion` | Historical identity public key at `event.integrityKeyVersion`. |

Identity signatures require support for the original signature algorithm.
An unsupported format version returns `valid: false`. A batch can mix
current and archived lines.

Verify one audit line:

```http
POST /v1/keeper/audit/verify
```

Body:

```json
{
  "event": {
    "id": "01J9Y3J7F8H4B8N8H5M6Y2K3Q1",
    "peerId": 1,
    "macKeyVersion": 3,
    "formatVersion": 5,
    "timestamp": 1760000000000,
    "event": "keeper.sign"
  },
  "mac": "..."
}
```

Response:

```json
{ "valid": true }
```

Verify a batch:

```http
POST /v1/keeper/audit/verify/batch
```

Body:

```json
{
  "logs": [
    {
      "event": {
        "id": "01J9Y3J7F8H4B8N8H5M6Y2K3Q1",
        "peerId": 1,
        "macKeyVersion": 3,
        "formatVersion": 5,
        "timestamp": 1760000000000,
        "event": "keeper.sign"
      },
      "mac": "..."
    }
  ]
}
```

Batch response is keyed by event id:

```json
{
  "01J9Y3J7F8H4B8N8H5M6Y2K3Q1": {
    "valid": true
  }
}
```

Required permission:

```text
tkeeper.audit.log.verify
```

## Integrity key rotation

Rotate the peer's identity and internal integrity keys:

```http
POST /v1/keeper/integrity/rotate
```

Required permission:

```text
tkeeper.integrity.rotate
```

One storage transaction rotates both keys. If either write fails, neither key changes.

New audit events and stored records use the new internal integrity key. Existing records and
events keep the key version they were written with. Keeper keeps every internal integrity key
version to verify them.

Rotation keeps historical identity public keys for legacy audit verification
and removes their private keys.

Restart every peer after rotation so peers trust the new identity key. Until restart,
peers that trusted the earlier key reject responses signed with its replacement.

Peers expose their current integrity public key on the internal API:

```http
GET /v1/integrity/publicKey
```

Response:

```json
{ "data": "base64-public-key" }
```

## Failure behavior

When audit is enabled, TKeeper checks sink availability before protected operations. At least one configured sink must be available.

When an event is written, the operation continues if at least one configured sink accepts the event before the audit timeout. If all configured sinks fail or miss the timeout, the operation fails with `AUDIT_FAILED`.

With multiple sinks, one acceptance is enough for the operation to continue. If delivery to an archive is mandatory, enforce and monitor it at the collector or deployment layer.

## Common problems

### Audit sink is down

If at least one sink is alive, operations continue. If no sink is available, protected operations fail with `AUDIT_NOT_AVAILABLE` before the crypto session starts.

### Verification fails

Send the full line from the sink to the peer in `event.peerId`. Check that the
peer is unsealed and retains the key version for that format.
