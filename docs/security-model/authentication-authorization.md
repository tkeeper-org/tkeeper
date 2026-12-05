# Authentication and authorization

Protected public API requests require authentication and an operation-specific permission. Key permissions can be scoped to a key id.

## Authentication modes

| Type | Header | Use |
| --- | --- | --- |
| `dev` | `X-DEV-TOKEN` | explicit opt-in deployments |
| `jwt` | `X-JWT-TOKEN` | production deployments |

Use JWT for production. Developer authentication requires an explicit build feature and runtime setting. If a deployment uses it outside development, protect the token and configuration as production credentials and restrict its permissions.

## Developer authentication

Developer authentication reads its token and permissions from `keeper.dev.config.location`. Build with `auth-dev`, which is excluded from `keeper.features=all`.

Example:

```hocon
keeper.dev {
  token = "dev-token"
  permissions = [
    "tkeeper.system.init",
    "tkeeper.system.unseal",
    "tkeeper.dkg.create",
    "tkeeper.key.*.public",
    "tkeeper.key.*.sign",
    "tkeeper.key.*.verify"
  ]
}
```

Build it into an artifact explicitly:

```bash
./gradlew :build -Pkeeper.features=auth-dev -Pkeeper.platforms=ecc
```

Then enable it at runtime:

```bash
-Dkeeper.dev.enabled=true
-Dkeeper.dev.config.location=/etc/tkeeper
```

## JWT authentication

JWT auth verifies token signature and claims against configured issuer metadata.

```hocon
auth {
  type = "jwt"

  jwt {
    jwks-location = "https://issuer.example/.well-known/jwks.json"
    issuer = "https://issuer.example"
    audience = "tkeeper"
    refresh = 15m
    clock-skew = 15s
  }
}
```

Tokens must contain:

- `kid` in the protected header
- `sub`
- `exp`
- the audience claim, `aud` by default
- `iss` equal to `auth.jwt.issuer`

`auth.jwt.issuer` is required. Startup fails without it.

TKeeper reloads the JWKS every `refresh`. A failed reload keeps the last loaded key set for
at most `jwks-max-age`, `24h` by default. After that, every token from the issuer is
rejected until a reload succeeds. See [Authentication](../deployment/configuration.md#authentication).

The audience claim may be a value or an array. TKeeper checks that it equals or contains
`auth.jwt.audience`.

`nbf` is optional. When present, TKeeper rejects the token before that time.

TKeeper accepts RSA, RSA-PSS, ECDSA, and ML-DSA-44, ML-DSA-65, and ML-DSA-87 signatures.
The issuer publishes ML-DSA verification keys as public `AKP` keys in its JWKS.
Set `post-quantum-only = true` in the issuer configuration to require ML-DSA.
Use the same setting on every peer. Existing key bindings for that issuer remain valid
only while the signing key is present and allowed by its algorithm policy.

### Claims

Settings that read token claims live in `auth.jwt.claims`:

```hocon
auth.jwt {
  issuer   = "https://issuer.example"
  audience = "tkeeper"

  claims {
    audience-claim = "aud"                                      # claim compared with audience

    required {                                                  # claims that must equal these strings
      tid = "11111111-2222-3333-4444-555555555555"
    }

    permissions {
      from = [
        "permissions",                                          # top-level claim name
        "/resource_access/tkeeper/roles",                       # JSON Pointer when it starts with "/"
        { claim = "cognito:groups", prefix = "prod:" }          # keep only values starting with "prod:"
      ]
      deny = ["tkeeper.key.*.destroy", "tkeeper.system.init"]   # never granted through a token
    }
  }
}
```

Every key is optional. Without the block, TKeeper compares `aud` with `audience` and reads
permissions from the `permissions` claim.

#### Audience claim

`audience-claim` names the top-level claim compared with `auth.jwt.audience`. Change it when the
identity provider does not put the client in `aud`. Amazon Cognito access tokens contain the app
client ID in `client_id` and set `aud` only when the client requests a resource binding:

```hocon
auth.jwt {
  issuer   = "https://cognito-idp.eu-central-1.amazonaws.com/eu-central-1_AbCdEf"
  audience = "<app-client-id>"

  claims {
    audience-claim = "client_id"
    required { token_use = "access" }
  }
}
```

Cognito ID tokens have no `client_id` claim, so they fail the audience check. `token_use` rejects
them a second time.

#### Required claims

`required` lists top-level claims that must be strings equal to the configured values. Use it to
bind tokens to a tenant or token type when `iss` and the audience alone are shared.

Quote claim names that contain `:` or `.`, such as `"cognito:groups" = "member"`.
TKeeper checks required claims after the signature for every JWT use, including grant issuance.

#### Permission claims

`permissions.from` lists the claims that contain permission patterns. Identity providers that cannot
add a `permissions` claim can use roles or groups instead.

For each configured claim, TKeeper:

1. Reads a string array, or a space-separated string such as `scope`. Other value types and
   non-string array items are ignored.
2. With `prefix`, keeps only values that start with it and removes the prefix. A negative value
   puts the prefix first: `prod:-tkeeper.key.hot-wallet.sign`.
3. Keeps values that start with `tkeeper.` or `-tkeeper.` and ignores everything else, such as
   `offline_access` or roles of other applications.

The result is the union of all configured claims plus each `deny` entry as a negative permission.
A negative permission from any source rejects the matching request. `deny` entries must start with
`tkeeper.` and are written without `-`. A token cannot remove them, so use `deny` for operations
that must never be granted through the identity provider.

A token whose kept values contain an invalid pattern is rejected with `UNAUTHENTICATED` and the
details `Invalid permission claim`. TKeeper does not drop the invalid value, because dropping a
negative permission would widen access. The log records the rejected pattern.

TKeeper gives a configured claim the same authority as the identity provider signature. Configure
only claims that administrators control, such as Entra ID app roles, Keycloak client roles, and Auth0
API permissions. Do not use attributes that users can edit, such as writable Cognito `custom:`
attributes or Okta profile attributes, or Entra ID group names created through self-service.

Prefer claims scoped to one client. Cognito groups and Keycloak realm roles apply to the whole
user pool or realm. When several environments share one, give each environment its own `prefix`.

Every peer validates forwarded tokens with its own configuration. Use the same `auth.jwt` block on
all peers.

| Identity provider | `audience-claim` | `permissions.from` |
| --- | --- | --- |
| Auth0 with RBAC | `aud` (default) | `permissions` (default) |
| Entra ID | `aud` (default) | `roles` from app roles; app roles are issued to users and to client-credentials applications |
| Keycloak | `aud` (default), with an audience mapper | `/resource_access/<client-id>/roles` from client roles |
| Cognito | `client_id`, with `required { token_use = "access" }` | `{ claim = "cognito:groups", prefix = "<environment>:" }` |

Assign the permission pattern itself as the role or group value, such as an Entra ID app role
with the value `tkeeper.key.cold-*.sign`.

### Several issuers

`auth.jwt.issuers` accepts tokens from several identity providers, such as a partner's
corporate SSO or the platform tokens of AI agents (Kubernetes service accounts, cloud workload
identity, GitHub Actions). See
[Several issuers](../deployment/configuration.md#several-issuers) for the configuration.

TKeeper uses the entry whose `issuer` equals the token's `iss`. The signature and every claim
rule are checked with that entry's JWKS and settings only, never with another entry's keys. A token with an unknown or missing `iss` is rejected with `Invalid issuer`.

#### Subjects

The keeper subject is the entry's `subject-prefix` followed by `sub`. With
`subject-prefix = "partner:"`, `sub = "alice"` becomes `partner:alice`, so an `alice` from
another provider is a different identity. The subject is what TKeeper records and compares:

- audit events (`auth.subject` and `auth.actor`);
- the subject bound into a mandate, and the check that the mandate's subject matches the
  caller when peers co-sign it;
- the initiator of a WebAuthn approver registration, which only that subject can finish;
- `GET /v1/keeper/control/me`.

One entry may omit the prefix and keeps `sub` unchanged. Add new issuers with a prefix and
leave the existing one without, so existing subjects do not change. A token from the entry
without a prefix is rejected with `Invalid subject` when its `sub` starts with another
entry's prefix, so it cannot impersonate a prefixed identity. Prefixes cannot equal or
start one another for the same reason.

Adding a prefix to an entry that had none changes its subjects. Pending approver
registrations and unexpired mandates of those users stop matching.

#### Limit

`claims.permissions.limit` is a ceiling for one issuer. A request needs a permission that the
token grants **and** that the limit allows. The limit never adds a permission. It uses the
same patterns as permissions, including `-` for exclusions:

```hocon
claims.permissions.limit = ["tkeeper.key.agent-*.sign", "-tkeeper.key.agent-treasury.sign"]
```

Use it so that the identity provider of a partner or an agent cannot grant administrative permissions,
whatever it puts into its tokens. Every peer validates forwarded tokens with its own
configuration and applies its own limit, so use the same `auth.jwt` configuration on all peers.
`GET /v1/keeper/control/me` returns the limit as `limit` next to `permissions`.

Approvals do not come from tokens. They are signatures from the approvers named in the Edict
policy, so adding an issuer does not let its users approve operations.

## Permission model

The optional [mandate module](../../features/mandate/README.md) authorizes a specific
operation for later execution. Issue it with a primary credential, then submit the
operation with `X-KEEPER-MANDATE` and any required approvals. The mandate replaces
the primary credential for that request. Current policies are checked again.

Permissions are explicit strings:

```text
tkeeper.key.{keyId}.sign
tkeeper.key.{keyId}.verify
tkeeper.key.{keyId}.public
```

Wildcards are supported:

```text
tkeeper.key.*.sign
tkeeper.key.prefix-*.sign
tkeeper.key.*.*
```

Wildcards match dot-separated permission segments. `tkeeper.key.*.sign` matches `tkeeper.key.wallet.sign`, but not `tkeeper.key.team.wallet.sign`.

Pattern segments contain lowercase letters, digits, `-`, `:` and at most one `*`. Empty segments,
`**`, and other characters are rejected because such a pattern could never match a permission.

Negative permissions remove access granted by a broader permission:

```text
tkeeper.key.*.sign
-tkeeper.key.hot-wallet.sign
```

This grants signing on all one-segment key ids except `hot-wallet`.

## Permission groups

| Permission | Allows |
| --- | --- |
| `tkeeper.system.init` | initialize keeper |
| `tkeeper.system.unseal` | unseal |
| `tkeeper.system.seal` | seal |
| `tkeeper.dkg.create` | create key identity |
| `tkeeper.dkg.rotate` | rotate key identity |
| `tkeeper.dkg.refresh` | refresh generation |
| `tkeeper.key.{keyId}.public` | read public key |
| `tkeeper.key.{keyId}.sign` | sign |
| `tkeeper.key.{keyId}.verify` | verify |
| `tkeeper.key.{keyId}.encrypt` | ECIES encrypt |
| `tkeeper.key.{keyId}.decrypt` | ECIES decrypt |
| `tkeeper.key.{keyId}.destroy` | destroy key generation |
| `tkeeper.storage.write` | trusted-dealer import |
| `tkeeper.consistency.fix` | run consistency fix |
| `tkeeper.expired.view` | read key-expiration indexes |
| `tkeeper.integrity.rotate` | rotate the key used to sign audit events |
| `tkeeper.audit.log.verify` | verify signed audit log lines |
| `tkeeper.compliance.inventory` | read asset inventory |
| `tkeeper.quorum.promote` | promote mono to threshold |
| `tkeeper.control.system` | read control-plane system state |
| `tkeeper.control.sinks` | read the state of audit sinks through the control plane |

Keep destructive and lifecycle permissions narrower than signing permissions.

## Internal peer authentication

Peer-to-peer calls use TKeeper's internal request signing. This is separate from public API authentication.

Internal requests include:

```text
X-INSTANCE-ID
X-INTENDED-FOR
X-TIMESTAMP
X-NONCE
X-KEY-ID
X-PUBLIC-KEY
X-BOOT-PROOF
X-SIGNATURE
```

The request signature binds the HTTP method, path, canonical query, body hash, intended peer, timestamp, nonce, boot proof, and any forwarded actor token. The nonce must be unique and the timestamp must be fresh. Accepted nonces share the persistent RocksDB replay store with four-eye approvals and are retained for `keeper.nonce-ttl` (12 hours by default). The configured retention must exceed the full 60-second internal request acceptance window. Physical FIFO cleanup can occur later.

The external JWT or dev token is forwarded on protected internal entrypoints. Signing,
DKG initialization, trusted-dealer import, destroy prepare, and consistency mutations
independently enforce actor permissions. Registry management entrypoints also check
their Approvers permissions. WebAuthn registration finish requires a valid
primary token and invitation, with no additional permission. The writer validates
the forwarded token independently. Protocol rounds, certified registry delivery and
marker-bound commit or cancellation calls use peer authentication and stored state.

A keeper also rejects these entrypoints from a peer configured with
`keeper.peers[].can-initiate = false`, after verifying that peer's request signature and before
authenticating the forwarded actor. Requests that a peer sends while taking part in an
operation that another peer started are still accepted from it. See
[Peer initiation](../deployment/configuration.md#peer-initiation).

On first contact, a peer proves its integrity key with the shared bootstrap token. After that, the integrity key is pinned for the lifetime of the process. If `keeper.peers[].tls-spki-sha256` is configured, TKeeper first verifies that the mTLS client certificate matches the claimed peer id. This removes network-first bootstrap enrollment from the trust decision.

Authenticated internal responses include the peer identity, request hash and nonce, response timestamp, body hash, boot proof, and `X-RESPONSE-SIGNATURE`. The caller verifies the status, media type, and body before accepting the response. Unsigned, replayed, cross-peer, or request-substituted responses are rejected.

Protected internal routes require TLS outside dev mode. Mutual TLS with per-peer SPKI binding authenticates the transport peer. When every peer has a pin, the pins replace the trust stores on both sides of the connection. See [Pins without trust stores](../deployment/configuration.md#pins-without-trust-stores). Signed requests and responses separately bind protocol content and session intent.

Protect the bootstrap token as cluster enrollment authority. Without mTLS SPKI binding, an attacker with network access to an unenrolled peer and knowledge of the token may be able to pin an attacker-controlled peer identity before the legitimate peer connects.

Forwarded bearer credentials remain visible to a malicious recipient peer. Use short-lived tokens, restrict protected internal paths, and enable internal mTLS. Sender-constrained external credentials require deployment-specific mTLS, DPoP, or request-signing support and are not inferred from an ordinary bearer token.

## Common failures

### `UNAUTHENTICATED`

The token is missing, invalid, expired, has the wrong issuer or audience, or is signed by a key not present in JWKS. Every token from an issuer is rejected while its JWKS has not reloaded for longer than `jwks-max-age`. The TKeeper log reports it.

`Invalid audience` means the claim named by `auth.jwt.claims.audience-claim` is missing or does not
contain `auth.jwt.audience`. `Invalid claim: <name>` means a required claim is missing or differs
from `auth.jwt.claims.required`.
`Invalid permission claim` means a kept permission value is not a valid pattern; the TKeeper log
names it.
`Invalid issuer` means `iss` matches no `auth.jwt.issuers` entry, or differs from `auth.jwt.issuer`.
`Invalid subject` means `sub` is missing, or a token from the entry without `subject-prefix` has a
`sub` that starts with another entry's prefix.

### `ACCESS_DENIED`

The token is valid, but its permissions do not allow the operation. The details contain the missing
permission: `Missing permission: tkeeper.key.hot-wallet.sign`. Check negative
permissions, `auth.jwt.claims.permissions.deny` and the issuer's `permissions.limit` too. A matching negative permission rejects the request
even when a broad grant matches.

`GET /v1/keeper/control/me` returns the permissions TKeeper resolved for the token, including local
deny entries, and the issuer's `limit` when one is set. Values ignored by the claim, prefix, or
namespace rules do not appear there.
