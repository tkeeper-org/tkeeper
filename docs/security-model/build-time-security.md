# Build-time security

Keeper packages each artifact with its selected capabilities and their required
security controls. A build fails if the required controls are missing or
conflicting. Packaging also rejects components forbidden by the selected profile
and code that violates protected access rules. Docker builds use a JAR that
passed these checks.

## What packaging guarantees

- **Fixed capabilities.** Adding a feature, cryptographic platform, or policy
  function requires a new artifact.
- **Protected actions.** The build rejects direct calls from public and peer
  request handlers to actions reserved for the services that authorize them.
  Protected reads of key material and writes to key state or the approver
  registry are limited to designated services.
- **Isolation from test controls.** Production artifacts exclude failure
  injection that can alter key material or protocol state.

The access guarantees apply to calls in packaged code. Keeper checks caller
identity, permissions, policy, approvals, and operation state while processing
the request.
Reflection, native code, and code loaded at runtime fall outside the build checks.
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
