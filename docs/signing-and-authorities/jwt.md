# JWT policies

The `jwt.claims` intent signs short-lived JSON Web Tokens with a P-256 key. A service that verifies ES256 tokens against a JSON Web Key Set can accept them without calling Keeper. The `keeper-ai` and `keeper-agentic-finance` [images](../deployment/images.md) include it. For a source build, use `-Pkeeper.features=jwt -Pkeeper.platforms=ecc`.

```edict
authority "test:jwt/cluster-access" {
    intent = "jwt.claims"
    version = "1.0.0"
    title = "Production cluster access for agents"

    config {
        issuer = "https://id.example.test"
        maxTtlSeconds = 900
    }

    approver lead {
        type = "public-key"
        id = "lead"
        algorithm = "ED25519"
        publicKey64 = "11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo="
    }

    input claims {
        iss: Text
        sub: Text
        aud: Text
        iat: Integer
        exp: Integer
        jti: Text
        role: Text
        groups: List<Text>?
    }

    policy "cluster-access" {
        deny if (claims.aud != "k8s-prod")
        allow if (claims.role == "viewer")
        require lead if (claims.role == "restarter")
    }
}
```

An agent can request a token only for its own subject. The `viewer` role is issued immediately. The `restarter` role needs an approval, and any other role is denied.

## Configuration

| Field | Value |
| --- | --- |
| `issuer` | Required. The exact `iss` claim, up to 2048 characters |
| `maxTtlSeconds` | Required. The longest token lifetime, from 1 to 3600 seconds |
| `typ` | Optional. The `typ` header, `JWT` by default. Use `at+jwt` for OAuth access tokens |
| `subject` | Optional. `caller` by default, which requires `sub` to be the authenticated caller. With `policy`, the policy decides who can request which `sub` |

## Token subject

By default, `sub` must equal the [authenticated caller](../edict/types-and-inputs.md#authenticated-caller), and a policy can't relax this check. For JWT authentication, the value includes the issuer's configured `subject-prefix`. If it doesn't match, Keeper returns `INVALID_INTENT` with the expected value.

The caller still sends `sub` because approvers sign the submitted claims. An approved request can't be used by another caller to get a token for itself.

A CI orchestrator or a backend can request tokens for other subjects. Set `subject` to `policy` and restrict the caller in the rules:

```edict
config {
    issuer = "https://id.example.test"
    maxTtlSeconds = 900
    subject = "policy"
}

policy "job-tokens" {
    allow if (caller.subject == "ci:orchestrator" and claims.sub in ["ci:build", "ci:deploy"])
}
```

With this setting, a policy that doesn't check `caller.subject` lets everyone who can sign with the key request a token for any subject that the rules allow.

## Claims

Declare every claim that a token may contain in `input claims`. Keeper rejects claims that the document doesn't declare. The declaration must include `iss`, `sub`, `aud`, `iat`, `exp`, and `jti`. Defaults are not accepted because Keeper signs only the submitted claims. Use an optional type such as `Text?` for a claim that can be absent.

If a claim name isn't an identifier, declare its [JSON name](../edict/types-and-inputs.md#json-field-names). This example declares an AWS session tag:

```edict
input claims {
    iss: Text
    sub: Text
    aud: Text
    iat: Integer
    exp: Integer
    jti: Text
    project: Text as "https://aws.amazon.com/tags/principal_tags/Project"
}
```

The policy reads `claims.project`, and the token contains the full claim name. AWS accepts session tags only if the role's trust policy allows `sts:TagSession`.

Keeper checks these rules before the policy, so a policy can't relax them:

- `iss` equals the configured `issuer`.
- `sub` equals the authenticated caller, unless `subject` is `policy`.
- `iss`, `sub`, `aud`, and `jti` are nonblank strings of at most 2048 characters. `aud` can also be an array with exactly one string. Declare it as `List<Text>` in that case.
- `iat`, `exp`, and the optional `nbf` are integers in Unix seconds. `exp` is later than `iat` and `nbf`.
- `exp` is in the future and at most `maxTtlSeconds` after both `iat` and the current time. `iat` is at most 30 seconds ahead of the current time.
- The complete token has at most 16384 characters.

Each participating peer applies the time limits with its own clock. Request a lifetime shorter than `maxTtlSeconds` to allow for clock differences between the caller and the peers.

The caller sets `exp` before approvals are collected, so waiting for an approver uses up the token's lifetime. If the token expires first, submit a new request.

## Request a token

```java
var claims = TKeeperJackson.signingNode()
        .put("iss", "https://id.example.test")
        .put("sub", "agent:deploy-bot")
        .put("aud", "k8s-prod")
        .put("iat", now)
        .put("exp", now + 600)
        .put("jti", UUID.randomUUID().toString())
        .put("role", "viewer");
var command = Command.of("test:jwt/cluster-access", new JwtClaims(claims));
var result = client.signature().compose(Sign.of(keyId, command), SignedJwt.class);
String token = result.token();
```

Pass `new JwtClaims("at+jwt", claims)` when the authority configures another `typ`. The [composer](composer.md) returns the compact token. Treat it as a bearer credential and keep it out of logs and operation journals.

Keeper builds the header. It contains `alg` with `ES256`, `typ`, and `kid` with the RFC 7638 SHA-256 thumbprint of the public key. The payload is the canonical JSON of the submitted claims, encoded as described in [typed JSON signing bytes](arbitrary-and-typed.md#signing-bytes).

## Key requirements

Signing requires a `P256` key and rejects a `tweak`. A key with a JWT authority can carry other JWT authorities only. AP2 and Mastercard VI authorities also sign JWS with P-256, and a verifier that ignores `typ` could accept one kind of token as the other.

## Publish the verification key

A verifier such as AWS reads two documents to check a token. Keeper serves both for each JWT key, without authentication:

```http
GET /v3/openid/{keyId}/.well-known/openid-configuration
GET /v3/openid/{keyId}/jwks
```

They answer only for an enabled P-256 key whose authorities are all `jwt.claims`. For any other key, and for a key that doesn't exist, Keeper returns `404` with `OPENID_NOT_FOUND`. The configuration also needs one `issuer` shared by the key's authorities. It must be an HTTPS URL without a query or fragment.

`jwks_uri` is the issuer followed by `/jwks`. A verifier takes the issuer from the token and adds `/.well-known/openid-configuration`, so the issuer must be the address where these documents are available.

| Where verifiers read the documents | `issuer` |
| --- | --- |
| Static storage. Copy both documents there. | `https://id.example.test` |
| Keeper, through a proxy that exposes only these two paths | `https://keeper.example.test/v3/openid/{keyId}` |

**Use static storage by default.** A verifier that reads from Keeper trusts one peer. If that peer is compromised, it can return its own key and issue valid tokens without the threshold. Before you copy the documents, request them from every peer and check that they are identical. Restrict who can change the copies, because anyone who can do that can make verifiers accept tokens that Keeper didn't sign.

The key set contains only the key of the active generation. After a rotation, tokens signed by the previous generation stop verifying once verifiers read the new key set. Until then, verifiers with the old key set reject new tokens. With static storage, copy the key set again right after the rotation. Refresh keeps the public key, so the documents don't change.

If an authority can't be loaded from its registry, Keeper logs a warning and returns `404`.

## Verify a token

The service must check the signature, `iss`, `aud`, and `exp`. A token can be presented repeatedly until it expires. Record `jti` when an action must run once. Keeper has no revocation list, so set `maxTtlSeconds` to the longest time a leaked token may stay valid.

The token grants whatever the receiving service associates with its claims. Restrict that role to the resources the policy is meant to cover.

See [Authorities](authorities.md) for OCI publication and [Authenticated caller](../edict/types-and-inputs.md#authenticated-caller) for the rules on `caller`.
