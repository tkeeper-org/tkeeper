# Initialization and unseal

Init writes the keeper identity and quorum settings into the sealed store.

TKeeper has two quorum modes:

- `mono`: `threshold = 1`, `total = 1`
- `threshold`: `threshold > 1`, `total >= threshold`

The mode is not a separate request field. TKeeper derives it from `threshold` and `total`.

Endpoint:

```http
POST /v1/keeper/system/init
```

Body:

```json
{
  "peerId": 1,
  "threshold": 2,
  "total": 3
}
```

Mono body:

```json
{
  "peerId": 1,
  "threshold": 1,
  "total": 1
}
```

Threshold body for one peer:

```json
{
  "peerId": 2,
  "threshold": 2,
  "total": 3
}
```

Required permission:

```text
tkeeper.system.init
```

Rules:

- `peerId` starts from 1
- `threshold` must be greater than 0
- `total` must be greater than 0
- `threshold` cannot be greater than `total`
- if `threshold` is `1`, `total` must also be `1`
- every peer in a threshold cluster must use the same `threshold` and `total`
- run init once per peer

If a fresh peer with no keys has incorrect quorum parameters, recreate its database and initialize it with the correct values. Before replacing a peer's database that already contains key state, follow [Backup and Recovery](backup-and-recovery.md) for the recovery procedure.

Peers can be initialized independently. The threshold parameters are the part that must match.

## Choosing a mode

Mono holds the full private key on one host. It retains authority policy and other controls, but host compromise exposes the key.

Threshold splits the key across peers. Signing and decryption need enough healthy peers, and fewer than `threshold` compromised peers cannot act alone. Choose the mode according to this custody requirement. See [Quorum Modes](../security-model/quorum-modes.md).

## Promoting mono to threshold

See [Quorum Promotion](../key-management/quorum-promotion.md).

If the selected seal provider needs recovery material, init returns it. With manual Shamir, that means unseal shares. Store them outside the node. The node remains sealed until it receives enough shares.

Manual Shamir response:

```json
{
  "threshold": 2,
  "total": 3,
  "shares64": ["...", "...", "..."]
}
```

Auto-unseal providers return `204 No Content` after successful init.

## Encrypting unseal shares with PGP keys

With manual Shamir, init can encrypt each unseal share to a custodian's OpenPGP public key. Pass the keys in the optional `pgp` field:

```json
{
  "peerId": 1,
  "threshold": 2,
  "total": 3,
  "pgp": [
    "-----BEGIN PGP PUBLIC KEY BLOCK-----\n...\n-----END PGP PUBLIC KEY BLOCK-----",
    "mQGNBGsMdrEBDAC7...",
    "mDMEaxwH1BYJKwYB..."
  ]
}
```

`pgp` must contain one key for each Shamir share, so its length must equal `keeper.providers.shamir.total`. The request's `total` is the number of cluster peers and does not affect the share count. Share `i` is encrypted to `pgp[i]`.

Each entry is one public key in one of these forms:

- an ASCII-armored block, as printed by `gpg --armor --export <key-id>`
- base64 of the binary key, as printed by `gpg --export <key-id> | base64`; line breaks are allowed

Rules:

- each entry contains exactly one public key; secret keys are rejected
- every key belongs to a different custodian: primary keys and encryption subkeys must not repeat
- each key needs an encryption subkey that is not expired or revoked
- RSA and ElGamal encryption keys need at least 3072 bits
- at most 255 entries, 64 KiB per entry, and 1 MiB in total

A custodian with two shares of a 2-of-3 split can unseal alone. If fewer people than shares are available, encrypt the remaining share to a backup key kept offline instead of giving a person a second share.

Response:

```json
{
  "threshold": 2,
  "total": 3,
  "shares64": ["hQIMA...", "hQGMA...", "hF4D..."],
  "pgpFingerprints": [
    "FEAC9879EC7190FC02F7CCEEFA987633D8824445",
    "8ADAC1AD82B02FA4E7BDDEBE768A48E3BB90CFF4",
    "E2AD4528F139E9CBC4FE32BFED9174073B01656D"
  ]
}
```

`shares64[i]` is the base64-encoded binary OpenPGP message for `pgp[i]`. `pgpFingerprints[i]` is the fingerprint of that key's primary key. The response contains no plain shares.

The custodian decrypts the share and submits the result to `POST /v1/keeper/system/unseal`.
For shares encrypted to classical keys, decrypt with GnuPG.

```bash
echo '<share from shares64>' | base64 -d | gpg --decrypt
```

For classical OpenPGP keys, TKeeper uses the encryption format the key announces. Keys that announce AEAD support, such as keys created by GnuPG 2.3 or later, receive an AEAD (OCB) message. Other keys receive a SEIPD v1 message that GnuPG 2.2 can decrypt.

TKeeper accepts OpenPGP certificates with `ML-KEM-768 + X25519` (v4 or v6) or `ML-KEM-1024 + X448` (v6) encryption subkeys. When a certificate includes a hybrid subkey, TKeeper encrypts the share only to its usable hybrid subkeys and rejects the certificate if none are usable. One `pgp` list can mix classical and hybrid certificates. [RFC 9980](https://www.rfc-editor.org/rfc/rfc9980.html)

For hybrid shares, use an OpenPGP tool with RFC 9980 support, such as Sequoia SOP. Pass the custodian's secret key file to `sqop decrypt`.

```bash
printf '%s' '<share from shares64>' | base64 -d | sqop decrypt '/path/to/secret-key.asc'
```

Without `pgp`, init returns plain shares as before and omits `pgpFingerprints`. Auto-unseal providers reject `pgp` with `SEAL_INIT_OPTIONS_NOT_SUPPORTED`.

If the keys are rejected, init doesn't create anything, and the node is still uninitialized.

Status response:

```json
{
  "sealedBy": "shamir",
  "state": "SEALED",
  "progress": {
    "threshold": 2,
    "total": 3,
    "progress": 0,
    "ready": false
  }
}
```

If the caller does not have `tkeeper.system.unseal`, `sealedBy` is hidden.

Status endpoints:

```http
GET /v1/keeper/system/status
GET /v1/keeper/system/health
GET /v1/keeper/system/ready
GET /v1/keeper/peerId
GET /v1/keeper/ping
```

## Common problems

### `KEEPER_ALREADY_INITIALIZED`

Init is one-time per node. Local re-init requires a fresh local DB.

### Wrong peer id

In threshold mode, peer ids are part of protocol state. Each node needs its own `peerId`.

### `INVALID_PGP_KEY`

Init rejected the `pgp` list. `details` names the entry, such as `pgp[1]`, and the reason:

- the number of keys differs from `keeper.providers.shamir.total`
- a key repeats
- an entry is not exactly one OpenPGP public key
- the key has no usable encryption subkey because it is expired, revoked, sign-only or too weak
- the certificate contains a hybrid subkey but has no usable ML-KEM encryption subkey

### `SEAL_INIT_OPTIONS_NOT_SUPPORTED`

The selected seal provider has no unseal shares to encrypt. Remove `pgp` from the request or select the `shamir` provider.

### Wrong threshold or total

For a fresh peer with no keys, recreate its database and initialize it with the cluster's `threshold` and `total`. Preserve existing key state through the [recovery procedure](backup-and-recovery.md).
