# TKeeper Hub API

`TKeeperClient.hub()` calls the TKeeper Hub REST API, grouped by resource. Set the client base URL to the Hub origin, such as `https://hub.example`, without `/v1` or a Keeper path.

```java
import org.exploit.tkeeper.sdk.TKeeperClient;
import org.exploit.tkeeper.sdk.auth.JwtTokenAuth;

try (var client = new TKeeperClient("https://hub.example", new JwtTokenAuth(accessJwt))) {
    var session = client.hub().session().getSession().body();
    var peers = client.hub().system().listKeeperPeers().body();
}
```

Custom TLS and proxy settings apply to Jettyx and the event transport
separately. Pass a JDK HttpClient for Hub events to the four-argument
constructor. Give it the same `SSLContext` and proxy, and turn redirects off:

```java
var events = HttpClient.newBuilder().sslContext(sslContext)
        .followRedirects(HttpClient.Redirect.NEVER).build();
try (var client = new TKeeperClient(jettyx, hubOrigin, new JwtTokenAuth(accessJwt), events)) {
    try (var stream = client.hub().operations().observeOperationEvents(operationId)) {
        var event = stream.read();
    }
}
```

Closing TKeeperClient closes active event requests and streams, but does not close
the caller-supplied HttpClient. Existing constructors use JVM-default trust/proxy
settings for SSE.

Hub calls send the SSO JWT as `Authorization: Bearer <token>`. `JwtTokenAuth` sends it this way to Hub and as `X-JWT-TOKEN` to Keeper. Jettyx `BearerAuth` also works. `hub().session().getAuthenticationConfig()` and the `hub().openid()` methods are public and don't send a token.

`HubSession.limit()` caps the permissions of the token's issuer. Hub allows an action only when both `permissions()` and `limit()` match it. A null limit means no cap.

| Accessor | Contract area |
| --- | --- |
| `session()` | public OIDC configuration and verified session |
| `keys()` | capabilities, authority resolution, create, import, refresh, rotate, destroy, quorum promotion, and public keys |
| `openid()` | public OpenID configuration and JSON Web Key Set of a JWT key |
| `identities()` | native identity catalog and authority schemas |
| `signatures()` | sign, compose, verify, policy emulation, and intent preview |
| `operations()` | journal, statistics, history, execution, JWT retrieval, cancellation, and SSE |
| `approvals()` | preparation, status, WebAuthn receipts, and signature receipts |
| `approvers()` | registry, conditional metadata, capabilities, self credentials, and invitations |
| `policies()` | capabilities, drafts, validation, simulation, releases, registry, imports, templates, and help |
| `compliance()` | inventory and audit verification |
| `expirations()` | inventory, apply, process, and expired entries |
| `system()` | Hub capabilities, peer discovery, native peer maintenance, and integrity verification |

Methods use the OpenAPI operation IDs. Pass `null` for an optional query parameter, or use an overload without it. Select peers by configured peer ID in `peerId`, not by origin. Pass cursors back unchanged. `ApproverFilter.metadata()` takes bare keys such as `team`, and the SDK sends `metadata.team`.

## Responses and submissions

Ordinary methods return `HttpResponse<T>` with `status()`, `headers()` and typed `body()`. Successful empty responses have a null body. This includes HTTP 204 and the destroy endpoint's HTTP 299. Refresh, rotate and destroy can instead return HTTP 202 with `OperationView` in `body()`.

Signing and composition return `HubCommandResult<T>`. HTTP 200 puts the native result in `result()`, and HTTP 202 puts the saved operation in `operation()`.

```java
import org.exploit.tkeeper.sdk.model.command.AuthorityCommand;
import org.exploit.tkeeper.sdk.model.hub.signature.SubmitSignatureRequest;

var request = new SubmitSignatureRequest(keyId, command);
var submitted = client.hub().signatures().sign(request, idempotencyKey);
if (submitted.status() == 202) {
    var operation = submitted.operation();
    // Review requirements and collect receipts for operation.operationId().
} else {
    var signature = submitted.result();
}
```

Refresh, rotate, destroy, sign, and compose require `Idempotency-Key`. Pick one key per business operation and store it with the exact request. The SDK never retries mutations or reconnects SSE on its own, so after an unknown transport outcome, check the operation state before you submit again.

Responses for a decoded Keeper operation include `X-OP-ID` and `X-OP-HASH64` (`HubHeaders.OPERATION_ID`, `HubHeaders.OPERATION_HASH64`) in `headers()`. The execute route returns them even when Keeper rejects the operation, and `HubException` keeps them with the other response headers.

`previewIntent(request)` decodes the artifact of a `SubmitSignatureRequest` without submitting it or evaluating a policy. `TransactionPreviewResponse.transaction()` is null for command types without preview support; otherwise it holds the format, the echoed artifact, the pinned authority, the network, format-specific `details` with numbers as strings and optional explorer links.

`compose(request, idempotencyKey)` returns a JSON result. Its overload with `Class<T>` decodes the result into existing native models such as `SignedEvmTransaction`, `SignedSolanaTransaction`, `PaymentCredential`, `SignedJwt`, `SignedSshCertificate` or `ThresholdSignature`.

Hub request models are in `model.hub`. Each lifecycle request sets its own mode. Refresh, rotate, destroy, and signing accept `InitialApprovals` with empty proofs. Leave it out and Hub assigns the approval context. A refresh or rotate without a policy has no policy, because Hub does not copy the previous one. Hub manages execution mandates itself.

Lifecycle authorities use `KeySetAuthorities`, which holds builtin IDs or digest-pinned OCI references. `KeySetAuthorities.arbitrary()` selects the builtin authority.

Policy source and draft requests use `AuthorityFormat.EDICT`, the only format Hub accepts. Policy responses include `engineVersion`, typed `inputTypes`, and diagnostics with severity, code, and source position. `PolicyType` keeps nested types, and holds exact default literals and integer bounds as strings. `listPolicies` filters by `PolicyCatalogState`, and each summary reports `DRAFT` or `PUBLISHED`. `publishPolicy` returns the published release, and publishing the same draft revision again returns the same release. Assign its OCI reference to keys separately.

`describePolicyScenario(source)` returns the scenario fields and declared contract or program methods for an unsaved source. `simulatePolicy` evaluates `PolicySimulationRequest` inputs and ordered `PolicySimulationCall` entries against that source without saving it or contacting Keeper. External policy decisions are assumed to allow, and `externalPdpAssumed()` reports when a rule relied on one. Set `PolicySimulationRequest.caller()` to test rules that read `caller`. Without it, Hub uses the signed-in user.

`listOperations` filters by exact `kind`, such as `key.create` or `intent:bitcoin.transaction`. The `evm` value selects every supported EVM intent. Operations expose `kind` and `codeCall`; `OperationView` also reports `automaticExecution`, the requested `signingPolicies` and the `policyBaseline` of the active generation. `operationStats()` returns the number of visible operations and how many of them are blocked or require review.

`executeOperation(operationId)` executes the collected receipts. Its overload accepts `OperationExecuteRequest` for the contract's legacy owner-supplied proofs. Check the returned operation state, because an HTTP 200 execution response can still be `FAILED` or `OUTCOME_UNKNOWN`.

Native catalog responses preserve `isError` and the complete `result` payload. Check `isError` even when HTTP succeeds; `catalog()` and `authority()` expose the existing typed native models, and `error()` exposes native error details. Authority configuration, command schemas and operation request/result objects retain their open JSON structure.

## JWTs

Request a token with `JwtClaims` and compose it into `SignedJwt`. If the policy allows it at once, the result contains the token. If it needs approval, wait until the operation is `SUCCEEDED`, then take the token:

```java
import org.exploit.tkeeper.sdk.model.SignedJwt;

var submitted = client.hub().signatures().compose(request, idempotencyKey, SignedJwt.class);
if (submitted.status() == 200) {
    var token = submitted.result().token();
}

// After the operation has been approved and has succeeded:
var token = client.hub().operations().takeOperationResult(operationId, SignedJwt.class).body().token();
```

Hub never puts the token or its signature in the operation, so `getOperation` doesn't return it. Only the requester can take an approved token, and only once. Hub deletes it at its `exp`, or after one hour if `exp` is later. Store the token before you discard the response. The call fails with HTTP 409 while the operation is unfinished. It fails with HTTP 410 and `RESULT_NOT_RETAINED` when the token was taken or has expired. Repeating `compose` with the same idempotency key after success also returns 410. For an operation submitted with `sign`, use `ThresholdSignature` as the result type.

`openid().getOpenIdConfiguration(keyId)` and `getOpenIdKeys(keyId)` return the documents that verifiers read. Hub answers 404 for a key without a JWT authority.

## Approvers and deadlines

Registration and metadata responses retain `ETag`. Pass it unchanged to `replaceApproverMetadata(ref, request, etag)`, and the SDK sends it as `If-Match`.

Approver metadata uses `Map<String, String>`, including the optional `displayName` field. Display names follow the length and format constraints in the Hub contract.

Hub invitation requests use `invitationToken`. Native Keeper registration's separate invitation format is not substituted. WebAuthn creation and assertion JSON has typed models in `model.hub.webauthn`. Binary browser fields stay base64url strings.

`initializeKeeper` accepts `KeeperInitData` with null `peerId`, `threshold` or `total` for values Hub already configured for the peer. The SDK omits null values. Peer views report the observed `initialization` and `sealShares`, the cluster manifest's `expected` values, the certificate pin state in `identity` and the manifest `deviations`.

Hub dates remain RFC 3339 strings. WebAuthn JSON `expiresAt` values remain Unix milliseconds, while native `X-EXPIRES-AT` headers remain Unix seconds. Reads and explicit retries do not renew deadlines.

## Operation events

```java
String lastEventId = null;
try (var events = client.hub().operations().observeOperationEvents(operationId, lastEventId)) {
    org.exploit.tkeeper.sdk.model.hub.operation.OperationEvent event;
    while ((event = events.read()) != null) {
        lastEventId = events.lastEventId();
        // Consume event and persist the resume position as needed.
    }
}
```

Events arrive as Hub sends them. EOF ends the connection. To continue, reconnect with the last received ID, or omit the ID to replay from the start. The ID must be an integer of at least -1. The stream exposes response headers, and closing either the stream or its `TKeeperClient` closes it.

## Errors

HTTP failures throw `HubException` with the status, headers, raw body, and parsed JSON when there is any. `getProblem()`, `getKeeperError()` and `getValidation()` expose the contract's structured error variants. Empty and non-JSON gateway errors still retain their HTTP diagnostics. `requiresSignIn()` checks `X-Hub-Session: required`. A native 401 that Hub forwards does not by itself mean the Hub session needs a new sign-in. `HubProblem.outcome()` preserves `NOT_SENT`, `UNKNOWN` or null.
