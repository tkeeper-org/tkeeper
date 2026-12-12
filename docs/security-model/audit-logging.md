# Audit logging

Audit logs use newline-delimited JSON. Format 7 records a request in two phases
with a shared `requestId` and a unique `id` per line.

- `START` records the event name, authenticated principal, HTTP method and path, and
  the IP address of the connection to the peer. IP addresses can identify clients
  or proxies. The record omits the source port, forwarded addresses, query
  parameters, credentials, and request body.
- `END` records the outcome and the crypto context, when available. It can also
  record policy decisions and approval requirements. Threshold protocols can
  report failed peers. When present, `bodyMac` contains the algorithm, key
  version, and Base64 MAC of the original request body under a separate purpose.

`auth.subject` identifies the principal on the current HTTP hop. On authenticated
peer requests, it identifies the peer. The optional `auth.actor` identifies the
external principal when a peer forwards that identity.

`event` is a stable dotted name for the operation, such as `command.sign`,
`identity.generate` or `system.unseal`. Peer-to-peer requests use the `peer.`
prefix, such as `peer.ecc.frost.init`. The name does not change when the route
changes. For signing and dry-run requests, `END` adds `command.type` and
`command.authorityId`. For key generation, `END` adds `context.mode`.

A signed line contains `event` and `proof`. The proof contains the key version and
the Base64 MAC. The MAC covers the canonical event and key version. Lifecycle
requests for seal and unseal can emit `{"event": {...}, "unsigned": true}` while
the peer is sealed. TKeeper signs the unseal `END` when the peer is unsealed at
that phase. Seal and unseal omit the body MAC and unseal shares.

Audit covers authenticated public and peer operations. Exclusions include
init and system status, health, readiness and ping, and `/v3/control/**` reads.
Unmatched routes and the public key used to bootstrap peer authentication
are also outside audit. The peer ID and configuration reads run without audit
while the peer is sealed.

An authentication failure increments one of two counters on the receiving peer.
The counters cover external and internal requests and reset when the process
restarts. Read them as `authenticationFailures` via
`GET /v3/control/audit/sinks` with `tkeeper.control.sinks`. The counters
store totals without client identifiers or per-request entries.

Registry writes add `context.approverRef` and `context.metadataRevision` to
`END`. Metadata values are covered by the body MAC.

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

The file sink acknowledges a write after appending the record. Set
`fsync = true` to wait for the filesystem sync before acknowledging it.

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

The socket sink acknowledges a write and flush on the TKeeper side. The
collector handles storage and retention. TKeeper treats a socket write that
exceeds `ack-timeout` as failed.

Timeouts accept HOCON durations. Values without units mean milliseconds and are deprecated. The socket's former `connect-timeout-millis` and `read-timeout-millis` names are deprecated aliases. `connect-timeout` and `read-timeout` take precedence when both forms are present. `read-timeout = 0ms` disables the socket read timeout. Other socket and file audit timeouts must be positive. Socket connect/read limits must fit a 32-bit millisecond value.

## Verification

Send the complete line to the originating peer while it is unsealed. Keeper
selects the verifier from the fields in the line and the event format.

| Line | Format | Key used for verification |
| --- | --- | --- |
| `proof` | `event.formatVersion: 7` or `6` | Internal integrity key at `proof.macKeyVersion`. |
| `unsigned: true` | `event.formatVersion: 7` or `6` | Returns `valid: false`. |
| `mac` | `event.formatVersion: 5` | Internal integrity key at `event.macKeyVersion`. |
| `signature` | No `formatVersion` | Historical identity public key at `event.integrityKeyVersion`. |

Identity signatures require support for the original signature algorithm.
An unsupported format version returns `valid: false`. A request can mix
current and archived lines.

```http
POST /v3/audit/verify
```

Send the lines as the `logs` array. The response maps each event ID to its
verification result. Use the event `id` for verification results and
`requestId` to correlate `START` with `END`.

Required permission:

```text
tkeeper.audit.log.verify
```

## Integrity key rotation

Rotate the peer's identity and internal integrity keys:

```http
POST /v3/integrity/rotate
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
GET /v3/peer/integrity/public
```

Response:

```json
{ "data": "base64-public-key" }
```

## Failure behavior

With audit enabled, configure a file sink, a socket sink, or both. An audited
operation waits for the first successful `START` write. If every configured sink
fails or times out, the request returns `AUDIT_NOT_AVAILABLE` before the
operation runs. An authenticated caller with seal permission can still seal
the peer. TKeeper logs an error when auditing the emergency seal fails.

If no sink acknowledges `END`, TKeeper logs an error with the `requestId`.
Unseal and routes that confirm a committed change still return their successful
response. This includes peer DKG completion, key generation, import,
destruction, recovery, and approver registry changes. For a signing request,
TKeeper returns `AUDIT_FAILED` and withholds the signature. A `START` without
its `END` leaves the outcome unknown in the audit log.

## Common problems

### Audit sink is down

Check whether the file sink has space and whether the socket endpoint is
reachable. At least one configured sink must complete its write within the
audit timeout.

### Verification fails

Send the full line from the sink to the peer in `event.peerId`. Check that the
peer is unsealed and retains the key version for that format.
