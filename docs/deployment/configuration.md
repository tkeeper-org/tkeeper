# Configuration

TKeeper reads config in this order:

1. JVM system properties
2. external config from `KEEPER_CONFIG_LOCATION` or `-Dkeeper.config.location`
3. profile config from `KEEPER_PROFILE` or `-Dkeeper.profile`
4. bundled `application.conf`
5. bundled `reference.conf`

External config can be:

- a file
- a directory with `application.conf`, `application.json`, or `application.properties`
- `classpath:...`

Multiple external locations are comma-separated. Earlier locations win because they are loaded first.

At startup, TKeeper rejects unknown settings under `keeper`, `auth`, `boot`, `sentry`, `oras` and `edict` with `Unknown flag: <name>`. Other top-level namespaces are ignored.
Core settings are always accepted. Optional module settings require that module in the build,
even when the setting disables a feature, such as `keeper.recovery = false`.

Configuration may contain bootstrap tokens or HSM PINs as well as registry credentials and trust-store passwords. Restrict access to these files and keep them out of source control. Inject secrets through the deployment's protected configuration mechanism. Do not expose resolved configuration in logs or support bundles.

## Entropy sources

Keeper seeds its shared HMAC-DRBG with system randomness. To also use an HSM while
sealing with Shamir shares, configure its PKCS#11 token separately.

```hocon
keeper.providers.selected = "shamir"

keeper.entropy.hsm {
  name = "entropy-token"
  library = "/path/to/pkcs11-library.so"
  slot-list-index = 0
}
```

Use either `slot` or `slot-list-index` to select a token. The library must expose
PKCS#11 random generation without a token login. The entropy configuration also
accepts `extra-attributes`. When both `keeper.entropy.hsm` and HSM sealing are
configured, the explicit entropy token takes precedence. When only HSM sealing
is configured, Keeper uses that token for entropy input.

Keeper reads each selected source at startup and before each request for shared
random bytes. If a configured source is unavailable, startup or the request
fails. A reported health failure or invalid sample length disables the
generator until the process restarts.

Profile config uses bundled files named `application-{profile}.conf`, `application-{profile}.json`, or `application-{profile}.properties`.

Dev auth config is separate. Include the feature when building:

```bash
./gradlew :build -Pkeeper.features=auth-dev -Pkeeper.platforms=ecc
```

Enable it at runtime with:

```bash
-Dkeeper.dev.enabled=true
-Dkeeper.dev.config.location=/etc/tkeeper
```

`auth-dev` is not included by `keeper.features=all`. It must be selected explicitly.

When the dev location is a directory, TKeeper looks for `dev.conf`, `dev.json`, or `dev.properties`. A direct path also works.

Example:

```bash
java \
  -Dkeeper.config.location=/etc/tkeeper \
  -Dkeeper.dev.config.location=/etc/tkeeper \
  -jar build/libs/tkeeper-4.3.0.jar
```

Minimal node config:

```hocon
auth { type = "dev" }

boot { token = "change-me" }

keeper {
  database { path = "/var/lib/tkeeper/db" }

  providers {
    selected = "shamir"
    shamir {
      total = 3
      threshold = 2
    }
  }

  server {
    public {
      host = "0.0.0.0"
      port = 8080
    }

    internal {
      host = "0.0.0.0"
      port = 9090
    }
  }

  peers = [
    { id = 2, internal-url = "http://keeper-2:9090" },
    { id = 3, internal-url = "http://keeper-3:9090" }
  ]
}
```

Common fields:

| Field | Meaning |
| --- | --- |
| `keeper.database.path` | RocksDB path |
| `keeper.server.public` | API users call this |
| `keeper.server.internal` | Peers call this |
| `keeper.peers` | Other peers in the cluster. Self is omitted |
| `keeper.providers.selected` | Seal provider id |
| `keeper.client.tls` | TLS for peer clients |
| `keeper.recovery` | Recovery-only runtime mode. Defaults to `false` |
| `keeper.authority.arbitrary.enabled` | Enables raw `arbitrary` signing. Defaults to `false` |
| `keeper.approval.ttl` | Four-eye approval lifetime |
| `keeper.approval.max-attempts` | Maximum protocol attempts per four-eye approval on each follower. Defaults to `12`, range `1` to `1024` |
| `keeper.webauthn.enabled` | Enables approver registration. Defaults to `false` |
| `keeper.webauthn.rp-id`, `rp-name`, `origins` | Registration RP and exact browser origins |
| `keeper.webauthn.registration-ttl` | Registration session lifetime. Defaults to `5m`, positive and at most `10m` |
| `keeper.nonce-ttl` | Persistent nonce replay retention and FIFO file TTL. Defaults to `12h` (`KEEPER_NONCE_TTL`) |
| `keeper.mandate.max-ttl` | Maximum mandate lifetime. Defaults to the smaller of `15m` and nonce retention |
| `keeper.mandate.max-attempts` | Maximum protocol attempts per mandate. Defaults to `12`, range `1` to `1024` |
| `keeper.session.*` | DKG, FROST, GG20, ML-DSA, ECIES, destroy session limits |

WebAuthn registration offers ES256 with the ECC platform and ML-DSA-44, ML-DSA-65, and ML-DSA-87
with the PQC platform. Configure the RP ID and exact
frontend origins consistently on every peer. They describe the approval frontend, not the Keeper
API hostname. The [registration guide](../api-reference/approvers.md#register-webauthn-from-a-hub)
contains a complete example.

`keeper.webauthn.enabled` controls registration. Approval assertions use the RP ID, origins and
credential parameters pinned in the key policy or registry descriptor. Disabling registration or
changing its origins does not revoke existing approval credentials. Changing a pinned credential
requires a new descriptor and REFRESH/ROTATE under the current policy.

`keeper.nonce-ttl` must be strictly greater than `keeper.approval.ttl` and the internal
authentication replay window of 60 seconds (a timestamp can be accepted up to 30 seconds
before and after its value). Invalid combinations are rejected when the keeper config is created.
Physical FIFO cleanup is asynchronous and can occur after the configured TTL.

Raw `arbitrary` signing must be enabled explicitly and consistently on every keeper in the cluster:

```hocon
keeper.authority.arbitrary.enabled = true
```

The equivalent environment variable is `KEEPER_AUTHORITY_ARBITRARY_ENABLED`. Leave the setting
turned off when every key uses a concrete OCI authority.

Coordinator-only endpoints can be turned off on a node:

```bash
-Dkeeper.coordinator.enabled=false
```

or:

```text
KEEPER_COORDINATOR_ENABLED=false
```

Use that for peers that only participate in threshold protocols.

`keeper.recovery=true` is fail-closed maintenance mode. Build the artifact with
`-Pkeeper.features=recovery` and the required platform selectors. The mode requires the recovery
feature in the artifact, public TLS, internal mTLS with client authentication, outbound client mTLS,
and a distinct `tls-spki-sha256` binding for every peer. Normal key operations and readiness are
blocked until the keeper is restarted with recovery turned off. See
[Backup and Recovery](backup-and-recovery.md).

After repair, replace the maintenance artifact with a production build that does not include the
`recovery` feature. Do not use the runtime flag as the only recovery deactivation step.

## Request bodies

Public and internal servers have separate limits for reading request bodies:

```hocon
keeper.server.public.request-body-timeout = 10s
keeper.server.public.request-body-max-timeout = 30s
keeper.server.public.request-body-min-rate = 1024

keeper.server.internal.request-body-timeout = 10s
keeper.server.internal.request-body-max-timeout = 30s
keeper.server.internal.request-body-min-rate = 1024
```

`request-body-timeout` sets the initial read timeout after the headers are parsed.
`request-body-min-rate` specifies how many bytes must be read to add one second, up to
`request-body-max-timeout` in total. With the defaults, reading 1 KiB extends the timeout
by one second, with a maximum of 30 seconds from the start of the request.

All values must be positive. The maximum must be at least the initial timeout.
Set both timeouts equal to use a fixed deadline.

The public environment overrides are `KEEPER_REQUEST_BODY_TIMEOUT`,
`KEEPER_REQUEST_BODY_MAX_TIMEOUT`, and `KEEPER_REQUEST_BODY_MIN_RATE`. The internal overrides
use the `KEEPER_INTERNAL_` prefix instead of `KEEPER_`.

Server-side delays before reading the body count toward the timeout. The limit also covers
bodies left unread after an early response. Once the body is fully read, the operation can
continue independently of this deadline. A timeout closes the connection. For HTTP/2 this
also ends other streams on that connection.

## Server TLS

TLS can use a keystore:

```hocon
keeper.server.public.tls {
  enabled = true
  key-store-path = "/etc/tkeeper/public.p12"
  key-store-password = "..."
  key-store-type = "PKCS12"
}
```

or certificate files:

```hocon
keeper.server.public.tls {
  enabled = true
  certificate-chain-path = "/etc/tkeeper/tls.crt"
  private-key-path = "/etc/tkeeper/tls.key"
}
```

When PEM refresh is enabled, TKeeper validates that the candidate private key matches the leaf
certificate before publishing it. A partial, malformed, or mismatched update is logged and the last
valid identity remains active until both files form a valid pair.

Public and internal servers have separate TLS blocks:

```hocon
keeper.server.public.tls { enabled = true }
keeper.server.internal.tls { enabled = true }
```

JWT authentication requires public-server TLS and fails startup when it is turned off.

The peer client must trust the internal server certificate when internal TLS is enabled:

```hocon
keeper.client {
  tls = true
  request-timeout = 30s
  connect-timeout = 500ms
  trust-store-path = "/etc/tkeeper/internal-truststore.p12"
  trust-store-password = "..."
}
```

Peer TLS requires mutual authentication. Enable TLS and client authentication on each internal server and configure its outbound client identity.

```hocon
keeper.server.internal.tls {
  enabled = true
  client-auth = true
  trust-store-path = "/etc/tkeeper/peer-ca.p12"
  trust-store-password = "..."
  trust-store-type = "PKCS12"
}

keeper.client {
  tls = true
  trust-store-path = "/etc/tkeeper/internal-truststore.p12"
  trust-store-password = "..."
  key-store-path = "/etc/tkeeper/peer-client.p12"
  key-store-password = "..."
  key-store-type = "PKCS12"
}
```

Peer TLS allows TLS 1.3 with `TLS_AES_256_GCM_SHA384` and the `X25519MLKEM768` key exchange. Peer certificates may use ML-DSA-44, ML-DSA-65, ML-DSA-87, ECDSA P-384 or P-521, or RSA keys of 3072 bits or more. RSA handshake signatures use RSA-PSS with SHA-384 or SHA-512. RSA CA signatures may also use PKCS#1 with SHA-384 or SHA-512. The same key requirements apply to the peer certificate chain and trust anchors.

Replace incompatible peer certificates and update their SPKI pins before upgrading. Each peer must connect over HTTPS and have both its server and client identity configured. Either identity can use a PEM certificate chain and private key or a key store.

`keeper.client.request-timeout` is the total peer request deadline and must be positive. `connect-timeout` may impose a shorter connection deadline. `0ms` leaves connection setup bounded by the total request deadline.

All configuration timeouts accept HOCON durations, such as `500ms`, `30s`, or `2m`.
Values without units remain milliseconds for compatibility (`30000` means `30s`), but that
notation is deprecated. Use `0ms` only for settings that explicitly support disabling the timeout.

Give every peer a distinct client certificate, then bind its configured peer id to that certificate's SPKI digest:

```hocon
keeper.peers = [
  {
    id = 2
    internal-url = "https://keeper-2:9090"
    tls-spki-sha256 = "base64-sha256-of-peer-2-client-certificate-spki"
  }
]
```

Compute the value from the client certificate:

```bash
openssl x509 -in peer-2-client.crt -pubkey -noout \
  | openssl pkey -pubin -outform DER \
  | openssl dgst -sha256 -binary \
  | openssl base64 -A
```

If one peer entry has `tls-spki-sha256`, every peer entry must have a valid, distinct pin. TKeeper also requires internal TLS client authentication and an outbound client identity in that configuration.

### Pins without trust stores

When every peer entry has `tls-spki-sha256`, the pins are enough to authenticate peers and
both trust stores become optional:

- the peer client accepts an internal server only if its certificate's SPKI matches the pin
  of the peer at that host and port, and the certificate is within its validity period;
- the internal server with `client-auth = true` accepts a client certificate only if its SPKI
  matches one of the peer pins. The peer authentication then checks that the pin belongs to
  the peer id that signed the request.

Self-signed peer certificates work in this mode. The peer identity can be PEM files instead
of a key store:

```hocon
keeper.server.internal.tls {
  enabled = true
  client-auth = true
  certificate-chain-path = "/etc/tkeeper/peer/tls.crt"
  private-key-path = "/etc/tkeeper/peer/tls.key"
  refresh-every = 1h
}

keeper.client {
  tls = true
  certificate-chain-path = "/etc/tkeeper/peer/tls.crt"
  private-key-path = "/etc/tkeeper/peer/tls.key"
  refresh-every = 1h
}
```

`keeper.client.private-key-password` is optional. `certificate-chain-path` and
`private-key-path` must be set together and cannot be combined with `key-store-path`. With
`refresh-every`, both identities are reread at that interval. A broken or mismatched pair is
logged and the last valid identity stays in use. Renew a certificate with the same key to keep
its pin.

If a trust store is also configured, TKeeper checks the chain against it as well as the pin.

mTLS restricts internal API access and protects forwarded actor credentials from network interception. With SPKI pins configured, it also binds the claimed peer id to its certificate. TKeeper still verifies signatures over peer requests because TLS does not bind protocol messages to TKeeper sessions.

Outside dev mode, protected peer protocol routes reject plaintext even if request signatures are otherwise valid. Health and integrity-public-key discovery remain available for deployment health checks and enrollment.

## Outbound trust

Keeper makes outbound HTTPS calls for the JWKS, OCI authority pulls, and the policy decision
point. These calls trust the system CAs. To also trust a private CA, list
PEM bundles under `keeper.trust`:

```hocon
keeper.trust {
  ca-files = ["/etc/tkeeper/ca/corporate.pem", "/etc/tkeeper/ca/partner.pem"]
  refresh-every = 1m
}
```

| Field | Default | Rule |
| --- | --- | --- |
| `ca-files` | `[]` | PEM files with one or more `CERTIFICATE` blocks |
| `refresh-every` | `1m` | how often the files are checked for changes; must be positive |

The listed certificates are added to the system CAs and never replace them. The JWKS fetch,
the ORAS client, and the PDP client use this trust, while peer TLS does not.

Keeper rereads the files at `refresh-every` and applies a change while it runs. A CA rotation
runs on the live keeper. Add the new CA next to the old one, wait for the change to be
applied, then remove the old CA. A missing, empty, or malformed file fails
startup. During a reload it is logged and the last valid trust stays in use.

Without `ca-files`, these clients use the JVM default trust, which `KEEPER_JAVA_TRUST_STORE`
can still replace.

## Peer initiation

By default, any configured peer can coordinate an operation that involves this keeper. Set
`can-initiate = false` on a peer to stop it from starting operations here:

```hocon
keeper.peers = [
  { id = 2, internal-url = "https://keeper-2:9090" }
  { id = 3, internal-url = "https://keeper-3:9090", can-initiate = false }
  { id = 4, internal-url = "https://keeper-4:9090", can-initiate = false }
]
```

The keeper then rejects every request from peer 3 or 4 that starts an operation, with
`ACCESS_DENIED`. This covers signing, key generation and import, key destruction, approver
registry changes, recovery, mandate issuance, and decryption. Peers 3 and 4 still take part in
operations that an allowed peer starts.

The setting applies only to the keeper that has it. Combine it with the threshold. In a
3-of-4 cluster where keepers 1 and 2 forbid initiation from 3 and 4, every operation needs keeper 1
or 2, so only keeper 1 or 2 can start one. Peers 3 and 4 cannot start an operation, even together.

Approver registry changes are ordered by the peer with the lowest ID and need every member.
Do not forbid initiation from that peer, or registry changes fail on every keeper.

Send requests to a keeper that the other peers allow to initiate. The keeper that receives a
request coordinates it. If that keeper is forbidden, the peers that forbid it reject their part
with `ACCESS_DENIED`. Each rejecting keeper logs `Peer <id> is not allowed to initiate <path>`.

## Authentication

JWT authentication is configured under `auth.jwt`:

```hocon
auth {
  type = "jwt"

  jwt {
    jwks-location = "https://issuer.example/.well-known/jwks.json"
    issuer = "https://issuer.example"
    audience = "tkeeper"
    refresh = 15m
    jwks-max-age = 24h
    clock-skew = 15s
  }
}
```

`issuer` is required, and the token `iss` claim must equal it. Startup fails with
`auth.jwt.issuer must be set` when it is missing or blank.

`refresh` defaults to `15m` and sets how often Keeper reloads the JWKS. A failed reload
keeps the last loaded key set. `jwks-max-age` defaults to `24h` and limits how long that key
set stays in use: when no reload has succeeded for longer than `jwks-max-age`, every token
from that issuer is rejected until the next successful reload. `jwks-max-age` must be greater
than `refresh` and at most `7d`; otherwise startup fails.

`audience` must be present in the token audience claim, `aud` by default. Tokens must contain
`exp`. `nbf` is honored when present.

`clock-skew` defaults to `15s` and accepts values from `0s` to `30s`. This tolerance
applies before `nbf` and after `exp`.

`post-quantum-only` defaults to `false`. Set it to `true` in `auth.jwt` or in an
individual `auth.jwt.issuers` entry to accept only ML-DSA signatures from that issuer.
JWTs are limited to 16,384 characters. JWKS files and HTTPS responses are limited to
one MiB and 128 keys.

Optional claim settings live in `auth.jwt.claims`:

```hocon
auth.jwt.claims {
  audience-claim = "client_id"

  required {
    token_use = "access"
  }

  permissions {
    from = ["roles", { claim = "cognito:groups", prefix = "prod:" }]
    deny = ["tkeeper.key.*.destroy"]
  }
}
```

| Field | Default | Rule |
| --- | --- | --- |
| `audience-claim` | `aud` | top-level claim compared with `audience`; a string must equal it, an array must contain it |
| `required.<name>` | none | non-empty string; the token claim must equal it |
| `permissions.from` | `["permissions"]` | non-empty list of claim names, JSON Pointers starting with `/`, or `{ claim, prefix }` objects |
| `permissions.deny` | `[]` | patterns starting with `tkeeper.`, applied as negative permissions to every token |

`permissions.limit` is also accepted here. See [Several issuers](#several-issuers).

Invalid entries fail startup with the field path:
`auth.jwt.claims.permissions.deny[0] must start with 'tkeeper.'`. See
[Authentication and authorization](../security-model/authentication-authorization.md#claims)
for the resolution rules.

Remote `jwks-location` and OIDC discovery URLs must use HTTPS. A local JWK set file or
`file:` URI is also supported. OIDC callbacks must use HTTPS, except for loopback callbacks
used during local development. A JWKS served under a private CA needs that CA in
[`keeper.trust.ca-files`](#outbound-trust).

### Several issuers

To accept tokens from more than one identity provider, list them under `auth.jwt.issuers`:

```hocon
auth {
  type = "jwt"

  jwt.issuers = [
    {
      issuer = "https://login.example.com"
      jwks-location = "https://login.example.com/.well-known/jwks.json"
      audience = "tkeeper"
      oidc {
        client-id = "tkeeper-hub"
        discovery-url = "https://login.example.com/.well-known/openid-configuration"
        callback-url = "https://hub.example.com/oidc/callback"
      }
    },
    {
      issuer = "https://idp.partner.example"
      jwks-location = "https://idp.partner.example/jwks"
      audience = "tkeeper"
      subject-prefix = "partner:"
      claims.permissions.limit = ["tkeeper.key.partner-*.sign", "tkeeper.key.partner-*.public"]
    },
    {
      issuer = "https://kubernetes.default.svc"
      jwks-location = "/var/run/tkeeper/k8s-jwks.json"
      audience = "tkeeper"
      subject-prefix = "k8s:"
      claims.permissions.limit = ["tkeeper.key.agent-*.sign"]
    }
  ]
}
```

Each entry takes the same fields as a plain `auth.jwt` block, including its own `refresh`
and `jwks-max-age`, and two more:

| Field | Default | Rule |
| --- | --- | --- |
| `subject-prefix` | none | added in front of `sub` to form the keeper subject; 1 to 128 characters, no whitespace |
| `claims.permissions.limit` | none | non-empty list of patterns starting with `tkeeper.`; a pattern may start with `-` |

Rules for the list:

- every entry sets `issuer`, and no two entries share it;
- every entry except at most one sets a `subject-prefix`. No prefix may equal or start
  another. The entry without a prefix keeps `sub` as the subject, so an existing
  deployment can add issuers without changing its subjects;
- at most one entry sets `oidc`. It is the sign-in that Hub offers;
- `auth.jwt.issuers` cannot be mixed with other fields directly under `auth.jwt`.

Keeper picks the entry whose `issuer` equals the token's `iss` claim and checks the signature
only with that entry's JWKS. A token with an unknown or missing `iss` is rejected.

A plain `auth.jwt` block without `issuers` also accepts `subject-prefix` and
`claims.permissions.limit`.

See [Several issuers](../security-model/authentication-authorization.md#several-issuers) for
how subjects and limits are enforced.

## Sessions

Session limits live under `keeper.session`:

```hocon
keeper.session {
  dkg { expire = 5m }
  destroy { expire = 5m }

  frost {
    expire = 5m
    max-rounds = 5
  }

  gg20 {
    expire = 15m
    max-rounds = 3
  }

  mldsa {
    expire = 5m
    max-rounds = 12
  }

  ecies {
    max-rounds = 3
  }
}
```

For ML-DSA, `max-rounds` limits complete signing attempts. Rejection sampling can stop an attempt even when all peers behave correctly. The default is `12`. Exhausting it returns `SESSION_MAX_ROUNDS_EXCEEDED` and does not identify a dead or malicious peer. Increase it only together with an end-to-end request deadline and latency monitoring.

## Audit

Configure a file sink, a socket sink, or both. An audited operation requires one successful START write.

```hocon
keeper.audit {
  enabled = true
  timeout = 1s

  file {
    directory = "/var/lib/tkeeper/audit"
    extension = "ndjson"
  }
}
```

Use a socket sink to send records to a collector. Set `fsync = true` on a file sink to sync writes before acknowledging them. See [Audit Logging](../security-model/audit-logging.md).

## ORAS

Configure registry access for OCI authorities:

```hocon
oras {
  insecure = false
  allowed-registries = ["registry.example.com"]
  username = "robot"
  password = "secret"

  registries {
    "registry.example.com" {
      token-origins = ["https://auth.example.com"]
      download-origins = ["https://storage.example.com"]
    }
  }
}
```

`allowed-registries` is mandatory for OCI authorities and matches the exact registry authority, including the port. An empty list denies all OCI pulls. HTTPS is the default. Use `insecure = true` only for an explicitly allowed local plain HTTP registry.

Use `registries` when a registry issues Bearer challenges through a separate token
service or redirects blob downloads to another origin. Quote each registry key and use the exact host and optional port from the OCI reference.
Omit the scheme and path, and add the registry separately to `allowed-registries`.

Origins contain only a scheme, host, and optional port. Token origins may receive configured registry credentials, while download origins receive
blob redirects without those credentials. The lists are independent and apply only to their
registry, and default to empty. The registry's own origin remains trusted.
Other origins are rejected unless listed. HTTP origins require `insecure = true`.

## External control-plane clients

Configure browser
security headers on the server hosting your frontend. See [Control-plane clients](control-plane-ui.md)
for the available discovery APIs and authentication requirements.

## Environment aliases

Common environment variables:

| Variable | Config field |
| --- | --- |
| `KEEPER_AUTH_TYPE` | `auth.type` |
| `KEEPER_BOOT_TOKEN` | `boot.token` |
| `KEEPER_DATABASE_PATH` | `keeper.database.path` |
| `KEEPER_AUDIT_ENABLED` | `keeper.audit.enabled` |
| `KEEPER_SEAL_SELECTED` | `keeper.providers.selected` |
| `KEEPER_SEAL_SHAMIR_TOTAL` | `keeper.providers.shamir.total` |
| `KEEPER_SEAL_SHAMIR_THRESHOLD` | `keeper.providers.shamir.threshold` |
| `KEEPER_HOST` | `keeper.server.public.host` |
| `KEEPER_PORT` | `keeper.server.public.port` |
| `KEEPER_INTERNAL_HOST` | `keeper.server.internal.host` |
| `KEEPER_INTERNAL_PORT` | `keeper.server.internal.port` |
| `KEEPER_TLS_ENABLED` | `keeper.server.public.tls.enabled` |
| `KEEPER_INTERNAL_TLS_ENABLED` | `keeper.server.internal.tls.enabled` |
| `KEEPER_CLIENT_TLS` | `keeper.client.tls` |
| `KEEPER_INTERNAL_TLS_CLIENT_AUTH` | `keeper.server.internal.tls.client-auth` |
| `KEEPER_INTERNAL_TLS_TRUST_STORE_PATH` | `keeper.server.internal.tls.trust-store-path` |
| `KEEPER_CLIENT_KEY_STORE_PATH` | `keeper.client.key-store-path` |
| `KEEPER_CLIENT_CERT_CHAIN_PATH` | `keeper.client.certificate-chain-path` |
| `KEEPER_CLIENT_PRIVATE_KEY_PATH` | `keeper.client.private-key-path` |

## Edict

### Policy limits

Set `edict.limits` to control how much work Edict can do when it compiles or evaluates a policy.
Use the same limits on every peer. This block matches the defaults when `edict.limits` is absent.

```hocon
edict.limits {
  source-characters = 65536
  tokens = 8192
  depth = 128
  operations = 100000
  values = 20000
  string-characters = 16384
  number-digits = 1024
  scale = 256
  compilation-operations = 1000000
}
```

| Field                    | Accepted range           | Meaning                                                                                                                         |
|--------------------------|--------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| `source-characters`      | 1 to 1,048,576           | Total length of the policy source in UTF-16 code units.                                                                         |
| `tokens`                 | 1 to 32,768              | Number of tokens the lexer can emit from one source file.                                                                       |
| `depth`                  | 1 to 128                 | Maximum nesting depth when parsing a policy or evaluating expressions and input values.                                         |
| `operations`             | Positive integer         | Work budget for one evaluation, shared across all actions in a batch. Edict charges more for operations that process more data. |
| `values`                 | 1 to 100,000             | Cumulative value budget for each compilation or evaluation. Tokens, input fields, and intermediate values count toward it.      |
| `string-characters`      | 1 to `source-characters` | Length of an individual text value in UTF-16 code units or a byte sequence in bytes.                                            |
| `number-digits`          | 1 to 4,096               | Numeric precision in decimal digits, including for integers.                                                                    |
| `scale`                  | 0 to 4,096               | Maximum absolute decimal scale. The scale of `0.001` is `3`.                                                                    |
| `compilation-operations` | Positive integer         | Work budget for one compilation, from reading tokens to checking types.                                                         |

In a partial `edict.limits` block, omitted `values` and `compilation-operations` default to
`10000` and `100000`, respectively.

### PDP

Configure external policy decision points under `edict.pdp` on every peer. The
`allowed-origins` list is empty by default, which blocks PDP calls. Add the HTTPS origins
your policies use. Entries match the scheme, host, and port regardless of path. Omit the
port to use 443. A wildcard such as `https://*.example.com` matches one subdomain level.

The remaining values below are the defaults.

```hocon
edict.pdp {
  allowed-origins = ["https://pdp.example.com"]
  connect-timeout = 750ms
  operation-timeout = 2s
  max-calls-per-operation = 2
  max-concurrent-requests = 128
  max-request-bytes = 64KiB
  max-response-bytes = 4KiB
}
```

| Field | Meaning |
| --- | --- |
| `connect-timeout` | Connection setup timeout |
| `operation-timeout` | Time for PDP calls in one evaluation, from the first call through acceptance of each parsed decision |
| `max-calls-per-operation` | Maximum requests per peer per evaluation |
| `max-concurrent-requests` | Maximum concurrent requests per peer |
| `max-request-bytes` | Maximum request body size |
| `max-response-bytes` | Maximum response body size |

Timeouts and limits must be positive. Set `edict.pdp.proxy` to route calls through an HTTP proxy.

```hocon
edict.pdp.proxy {
  host = "egress.example.com"
  port = 3128
}
```

The proxy must accept `CONNECT` without proxy credentials. Keeper verifies the PDP's
TLS certificate inside the tunnel. Omit `proxy` for a direct connection.

See [Policy decision points](../edict/policy-decision-points.md) for the request format.

## Common problems

### Peer calls fail

Check `keeper.peers`. Each node lists the other peers, not itself.

An operation that fails with `ACCESS_DENIED` from a peer while its permissions are correct can be
blocked by that peer's `can-initiate = false` for the coordinator. Check the peer's log for
`is not allowed to initiate` and see [Peer initiation](#peer-initiation).

### Authority OCI pull fails with TLS errors

Local registry over plain HTTP:

```hocon
oras {
  insecure = true
  allowed-registries = ["registry:5000"]
}
```

Real registry over HTTPS:

```hocon
oras {
  insecure = false
  allowed-registries = ["registry.example.com"]
}
```

Registry with a certificate from a private CA: add the CA to
[`keeper.trust.ca-files`](#outbound-trust).
