# Build-time security

Build-time checks catch accidental violations of existing security guarantees when
developers add new features. Keeper packages each artifact with the selected
capabilities and their required security controls. The build fails if a required
control is missing, providers conflict, or code violates protected access rules.
Packaging also rejects components forbidden by the selected profile. Docker builds
use a JAR that passed these checks.

## What packaging guarantees

- **Fixed capabilities.** Adding a feature, cryptographic platform, or policy
  function requires a new artifact.
- **Fixed service registry.** Keeper uses the service registrations generated
  for the selected build profile. Runtime discovery through the classpath or
  `ServiceLoader` is off. The registry also rejects late binding.
- **Protected actions.** The build rejects direct calls from public and peer
  request handlers to actions reserved for the services that authorize them.
  Protected reads of key material and writes to key state or the approver
  registry are limited to designated services.
- **Isolation from test controls.** Production artifacts exclude failure
  injection that can alter key material or protocol state.

The verifier checks method references in packaged JVM bytecode. Keeper checks caller
identity, permissions, policy, approvals, and operation state while processing
the request.
See [Security assurance](security-assurance.md) for tested behavior.

## Deployment artifacts

| Artifact | Use |
| --- | --- |
| Production JAR or versioned production image | Deployment with the selected features and platforms |
| `*-production-test.jar` or `exploit/tkeeper:production-it` | Transport and authentication tests only |
| `*-integration.jar` or `exploit/tkeeper:dev` | Integration and failure-injection tests only |

## Building from source

For build commands, feature selection, and checks for your deployment platform,
see [Build and features](../deployment/build-and-features.md).

## Deployment checks

These guarantees apply to the artifact that passed the checks. Protect the build
host and verify the source of downloaded artifacts.

Configure [authentication and peer access](authentication-authorization.md) and
[audit logging](audit-logging.md) for the deployment. Verify TLS, host libraries,
and access to your KMS or HSM in the target environment.
