# `qjwt`

`qjwt` accepts compact JWTs and verifies them against a trusted JWKS. It supports
ML-DSA-44, ML-DSA-65 and ML-DSA-87 with RFC 9964 `AKP` keys, plus RSA,
RSA-PSS and ECDSA used by Keeper.

## Verify tokens

```java
try (var keys = JwksCache.https(jwksUri, tlsContext, Duration.ofMinutes(5), Duration.ofHours(24))) {
    var verifier = JwtVerifier.builder()
            .keySource(keys)
            .issuer("https://issuer.example")
            .audience("tkeeper")
            .allowedAlgorithms(Set.of(JwtAlgorithm.ML_DSA_65))
            .postQuantumOnly()
            .build();

    var verified = verifier.verify(token);
}
```

Select the JWKS endpoint from trusted issuer configuration. For fixed keys use
`Jwks.parse` and `.keys(...)`. For automatic refresh use `JwksCache.https` or
`JwksCache.file`. The cache replaces its snapshot only after a successful
refresh. A replacement takes effect in full, including key removals. The last
argument is the maximum snapshot age: when no refresh has succeeded for longer
than that, the cache returns an empty key set and every token is rejected until
the next successful refresh. The maximum age must exceed the refresh interval
and be at most seven days.

The verifier binds the protected header's `kid` and `alg` to an eligible key.
An `exp` claim is required. The verifier enforces `nbf` when present and matches
issuer and audience against the configured values.
`.audienceClaim(...)` selects an audience claim other than `aud`.
`.clock(...)` supplies the clock for validity checks and defaults to UTC system time.
`.clockSkew(...)` accepts zero to 30 seconds and defaults to zero.
A custom `.claimValidator(...)` runs after the standard checks.
If routing across issuers, use `unverifiedIssuer` to select trusted
configuration and then verify the same token against that policy. The routing
parser retains the root `iss` and checks the rest of the payload in place.

## Resource limits

- JWTs default to 16 KiB of compact ASCII. `.maxTokenLength(...)` can raise the
  limit to 256 KiB. The decoded protected header is limited to 1 KiB and key
  IDs to 256 characters.
- Claims parsing allows up to 2,048 JSON values, with at most 256 entries per
  container. JSON depth and scalar lengths have separate bounds. Signature
  verification precedes claim materialization.
- JWKS supports up to 128 keys in 1 MiB of UTF-8 input. HTTPS checks the status
  and declared length before consuming the body. Public keys are imported
  after the set passes identifier and key material checks. Supported RSA moduli
  are 2,048 to 8,192 bits and public exponents are at most 32 bits.

## Optional signing API

`JwtSigner` is a local signing utility. It accepts a Java RSA or EC key pair,
a 32-byte ML-DSA seed, or a private RFC 9964 `AKP` JWK. Set the algorithm with
`.algorithm(...)` and pass JSON claims to `.sign(...)`. Publish
`signer.publicJwk()` when a verifier needs the public key. The default key ID
is the JWK thumbprint. Concurrent signing calls can share a signer. Closing it
waits for active key operations to finish.

## Tests

`./gradlew :libs:qjwt:check` checks the three JOSE vectors from RFC 9964
Appendix A.1, the RSA and ECDSA examples from RFC 7515, and generated ML-DSA JWTs
against the JDK provider. The suite also exercises bounded parsing, key refresh
over HTTPS and from a file, and concurrent calls to the same verifier.
