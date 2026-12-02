# TKeeper Hub API

`TKeeperClient.hub()` implements the TKeeper Hub REST contract, grouped by resource. Set the client base URL to the Hub origin, for example `https://hub.example`, without `/v1` or a Keeper path.

```java
import org.exploit.tkeeper.sdk.TKeeperClient;
import org.exploit.tkeeper.sdk.auth.JwtTokenAuth;

try (var client = new TKeeperClient("https://hub.example", new JwtTokenAuth(accessJwt))) {
    var session = client.hub().session().getSession().body();
    var peers = client.hub().system().listKeeperPeers().body();
}
```

For a private CA, mutual TLS or an HTTP proxy, configure both Jettyx and the SSE
transport explicitly. Jettyx 0.2 does not expose its HTTP client settings. The
four-argument constructor accepts a caller-owned JDK HttpClient for Hub events;
configure it with the same SSLContext/proxy and keep redirects disabled:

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

Hub calls send the existing SSO JWT as `Authorization: Bearer <token>`. `JwtTokenAuth` is adapted for Hub calls; native Keeper calls retain their `X-JWT-TOKEN` behavior. Jettyx `BearerAuth` is also supported. Public authentication discovery, `hub().session().getAuthenticationConfig()`, omits authentication.

| Accessor | Contract area |
| --- | --- |
| `session()` | public OIDC configuration and verified session |
| `keys()` | capabilities, authority resolution, create, import, refresh, rotate, destroy, quorum promotion and public keys |
| `identities()` | native identity catalog and authority schemas |
| `signatures()` | sign, compose, verify, policy emulation and intent preview |
| `operations()` | journal, statistics, history, execution, cancellation and SSE |
| `approvals()` | preparation, status, WebAuthn receipts and signature receipts |
| `approvers()` | registry, conditional metadata, capabilities, self credentials and invitations |
| `policies()` | capabilities, drafts, validation, simulation, releases, registry, imports, templates and help |
| `compliance()` | inventory and audit verification |
| `expirations()` | inventory, apply, process and expired entries |
| `system()` | Hub capabilities, peer discovery, native peer maintenance and integrity verification |

Methods use the OpenAPI operation IDs. Optional query parameters can be passed as `null`; overloads omit them. Peer selectors are configured peer IDs, passed as `peerId`, rather than origins. Cursors are opaque and preserved unchanged. `ApproverFilter.metadata()` accepts bare keys such as `team`; the SDK sends `metadata.team`.

## Responses and submissions

Ordinary methods return `HttpResponse<T>` with `status()`, `headers()` and typed `body()`. Successful empty responses have a null body. This includes HTTP 204 and the destroy endpoint's HTTP 299. Refresh, rotate and destroy can instead return HTTP 202 with `OperationView` in `body()`.

Signing and composition return `HubCommandResult<T>`. HTTP 200 contains the native result in `result()`; HTTP 202 contains the saved operation in `operation()`.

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

`Idempotency-Key` is mandatory for refresh, rotate, destroy, sign and compose. Choose it at the business-operation boundary and retain it with the exact request. The SDK does not retry mutations or reconnect SSE automatically. An unknown transport outcome requires reconciliation before another submission.

Responses for a decoded Keeper operation include `X-OP-ID` and `X-OP-HASH64` (`HubHeaders.OPERATION_ID`, `HubHeaders.OPERATION_HASH64`) in `headers()`. The execute route returns them even when Keeper rejects the operation, and `HubException` keeps them with the other response headers.

`previewIntent(request)` decodes the artifact of a `SubmitSignatureRequest` without submitting it or evaluating a policy. `TransactionPreviewResponse.transaction()` is null for command types without preview support; otherwise it holds the format, the echoed artifact, the pinned authority, the network, format-specific `details` with numbers as strings and optional explorer links.

`compose(request, idempotencyKey)` returns a JSON result. Its overload with `Class<T>` decodes the result into existing native models such as `SignedEvmTransaction`, `SignedSolanaTransaction`, `PaymentCredential` or `ThresholdSignature`.

Hub-specific requests live under `model.hub`. Lifecycle requests fix their respective mode. Refresh, rotate, destroy and signing accept `InitialApprovals` with empty proofs; omit it to let Hub assign the approval context. Omitted refresh/rotate policy stays omitted: Hub does not inherit the previous policy. Hub execution mandates are managed by the server.

Lifecycle authorities use `KeySetAuthorities`, containing builtin IDs or digest-pinned OCI references. For example, `KeySetAuthorities.arbitrary()` selects the builtin authority.

Policy source and draft requests use `AuthorityFormat.EDICT`, the only format Hub accepts. Policy responses expose `engineVersion`, typed `inputTypes` and diagnostics with severity, code and source position. `PolicyType` preserves nested types, exact default literals and integer bounds as strings. `listPolicies` filters by `PolicyCatalogState`, and each summary reports `DRAFT` or `PUBLISHED`.

`describePolicyScenario(source)` returns the scenario fields and declared contract or program methods for an unsaved source. `simulatePolicy` evaluates `PolicySimulationRequest` inputs and ordered `PolicySimulationCall` entries against that source without saving it or contacting Keeper. External policy decisions are assumed to allow, and `externalPdpAssumed()` reports when a rule relied on one.

`listOperations` filters by exact `kind`, such as `key.create` or `intent:bitcoin.transaction`. The `evm` value selects every supported EVM intent. Operations expose `kind` and `codeCall`; `OperationView` also reports `automaticExecution`, the requested `signingPolicies` and the `policyBaseline` of the active generation. `operationStats()` returns the number of visible operations and how many of them are blocked or require review.

`executeOperation(operationId)` executes the collected receipts. Its overload accepts `OperationExecuteRequest` for the contract's legacy owner-supplied proofs. Inspect the returned operation state: an HTTP 200 execution response can contain `FAILED` or `OUTCOME_UNKNOWN`.

Native catalog responses preserve `isError` and the complete `result` payload. Check `isError` even when HTTP succeeds; `catalog()` and `authority()` expose the existing typed native models, and `error()` exposes native error details. Authority configuration, command schemas and operation request/result objects retain their open JSON structure.

## Approvers and deadlines

Registration and metadata responses retain `ETag`. Pass it unchanged to `replaceApproverMetadata(ref, request, etag)`; the SDK sends the quoted value as `If-Match`.

Approver metadata uses `Map<String, String>`, including the optional `displayName` field. Display names follow the length and format constraints in the Hub contract.

Hub invitation requests use `invitationToken`. Native Keeper registration's separate invitation format is not substituted. WebAuthn creation/assertion JSON has typed models under `model.hub.webauthn`; binary browser fields remain base64url strings.

`initializeKeeper` accepts `KeeperInitData` with null `peerId`, `threshold` or `total` for values Hub already configured for the peer. The SDK omits null values. Peer views report the observed `initialization` and `sealShares`, the cluster manifest's `expected` values, the certificate pin state in `identity` and the manifest `deviations`.

Hub dates remain RFC 3339 strings. WebAuthn JSON `expiresAt` values remain Unix milliseconds, while native `X-EXPIRES-AT` headers remain Unix seconds. Reads and explicit retries do not renew deadlines.

## SSE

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

Events are delivered as they arrive. EOF ends one connection; explicitly reconnect with the last received ID. Omit the ID to replay from the beginning. The stream accepts a signed int64 version of at least -1, exposes response headers and closes through either its own `close()` or the owning client.

## Errors and tests

HTTP failures throw `HubException`, preserving status, headers, raw body and parsed JSON when available. `getProblem()`, `getKeeperError()` and `getValidation()` expose the contract's structured error variants. Empty and non-JSON gateway errors still retain their HTTP diagnostics. `requiresSignIn()` checks `X-Hub-Session: required`; a forwarded native 401 alone does not request a new Hub session. `HubProblem.outcome()` preserves `NOT_SENT`, `UNKNOWN` or null.

Run the SDK unit suite with `./gradlew :sdk:test`. Its bundled [contract snapshot](src/test/resources/hub/openapi.json) covers all 88 operations, every documented success status, models, required nulls, request encoding, headers, error envelopes, mutation retry behavior and streaming/resume behavior. Tests use local HTTP stubs.
