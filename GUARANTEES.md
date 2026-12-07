# TKeeper guarantees

[GUARANTEES.yaml](GUARANTEES.yaml) is the registry of security and correctness
guarantees that TKeeper provides. Each entry states one guarantee, the code that
enforces it, the threats it answers, and the executable evidence for it. This
document defines how an entry is written and how it is verified.

The [threat model](docs/security-model/threat-model.md) describes attackers and
assets. The registry describes what the code guarantees against them. The
[security assurance](docs/security-model/security-assurance.md) document explains
the evidence to readers. When they disagree, the code and its tests decide, and
the registry and documents are corrected.

## Guarantee definition

A guarantee is a claim about observable behavior at a trust boundary:

- the actors that can affect an asset and the entrances and conditions that
  allow it;
- which effects never occur, including after rejection, failure, retry or race;
- which resource bounds hold for input the caller controls.

A feature description is not a guarantee. "Keeper supports FROST" is a feature.
"A FROST signature is produced only from a quorum of valid contributions, and a
peer that sends an invalid contribution is rejected and attributed" is a
guarantee.

## Entry format

```yaml
- id: G-PROTO-FROST
  title: FROST signing accepts only valid contributions
  claim: >
    Exact statement of the guarantee: expected effect, forbidden effects,
    conditions and bounds.
  threats: [T-7]
  scope:
    - platform-ecc/src/main/kotlin/org/exploit/keeper/platform/ecc/signer/**
  enforcement: >
    Where the decision is made: the operation owner, the check, and what runs
    before it.
  assumptions: [Conditions the guarantee depends on but does not enforce.]
  checks:
    functional:
      status: covered
      evidence: [integration-tests/functional:FailureInjectionTests#validFrostSigningTranscriptPasses]
    security:
      status: covered
      evidence: [integration-tests/functional:FailureInjectionTests#frostSigningTranscriptRejectsMaliciousInput]
    fuzz:
      status: covered
      evidence: [platform-ecc:SecurityProtocolStateFuzzTest]
  gaps: [Known missing evidence, stated as the scenario that is not checked.]
```

| Field | Meaning |
| --- | --- |
| `id` | Stable identifier `G-<DOMAIN>-<NAME>`. An id is never reused for a different claim. |
| `title` | The guarantee in one line. |
| `claim` | The guarantee itself. It must be falsifiable: a test can show it does not hold. |
| `threats` | Threat identifiers from the threat model. Empty only for correctness guarantees. |
| `scope` | Repository paths (glob) of the code that enforces or can violate the guarantee. |
| `enforcement` | The enforcement point and what runs before it. |
| `assumptions` | Conditions outside the code that the claim depends on: what the operator, the environment or a dependency must provide. Name the provider. An assumption needs no test, and its failure is not a defect of the guarantee. |
| `checks` | The functional, security, and fuzz checks. |
| `gaps` | Required cases that no passing test verifies yet. Include the closest evidence or control when one applies. |
| `drift` | Statements in documentation that the code contradicts. |

## Evidence references

An evidence reference has the form `<module>:<Class>` or `<module>:<Class>#<method>`.
`<module>` is the repository directory that holds the test sources, such as
`platform-ecc`, `features/recovery/ecc`, `integration-tests/functional` or
`buildSrc`. The root project is `tkeeper`. Release script tests use
`scripts/release`. Build tasks are referenced as `task:<path>`, such as
`task:artifactIsolationTest`.

Give the method when the class covers several guarantees. A class reference
claims that every case in the class supports the guarantee.

A reference identifies the test for a claim. Record results for the tested
revision. The Release Gate runs the regular suites. The performance suite and
`./gradlew :platform-ecc:secretTimingTest` run separately and report results for
their measurement environment. A skipped test doesn't count as evidence.

## Verification dimensions

Each guarantee is checked in three dimensions. A dimension is either evidenced,
partially evidenced, missing, or inapplicable with a stated reason.

### Functional: it does what is intended

The valid path produces the correct observable result through a real entrance.

- Exercise the operation owner, not only a helper behind it.
- Check the result with an independent oracle, such as a published vector, an
  independent verifier, another library, or a separately computed value. An encoder and decoder that
  share a bug do not verify each other.
- Cover every supported variant the claim names: curves, schemes, authorities,
  seal providers, storage formats.
- Prefer a functional integration test for behavior that crosses components or
  peers. A unit test covers the mechanism but does not replace the scenario.

### Security: it does not do what it must not

Use the threats and assumptions of the claim to identify cases that could
violate it. Verify the expected rejection and check that the forbidden effect
did not occur.

### Fuzz: parameters do not change behavior outside the contract

Generated inputs show that the guarantee holds for the whole input space, not
only for hand-picked cases.

- Property tests generate valid and invalid inputs and compare the result with a
  model. Typical properties include canonical round trips, order independence,
  uniqueness, one winner under concurrency, legal transitions, and bounded
  cost.
- Coverage-guided fuzzing (Jazzer) explores parsers, decoders, and state machines
  that consume untrusted bytes. The saved corpus runs as a regression in the
  Release Gate. Campaigns run with `./gradlew securityFuzz` and the module fuzz
  tasks.
- A fuzz target asserts the guarantee itself, beyond crash freedom. It checks for
  controlled rejection and unambiguous encodings, and checks that state is
  unchanged after a rejection.

Fuzzing is inapplicable when the guarantee has no caller-controlled input space,
such as a build-time inventory check or a fixed known-answer test. State the
reason in the entry.

### Status values

Assign a status to each dimension under `checks`. Use the claim and its
assumptions to identify the required cases. Cases can share evidence when the
same control applies and the expected outcome is the same.

| Status | Meaning |
| --- | --- |
| `covered` | Passing tests verify every required case. |
| `partial` | Passing tests verify some required cases. List the remaining cases in `gaps`. |
| `gap` | The dimension applies, and no passing test verifies a required case. |
| `n/a` | The dimension does not apply. `reason` is required. |

Describe each unverified case and its expected outcome. If an existing test
covers a narrower case or a separate control reduces the risk, state where
that evidence or control applies.

A limit is not a gap. When the code does not enforce a property, state the
boundary in the claim, or record it under `assumptions` when the operator,
the environment or a dependency provides it. A gap names a case the claim
requires and a test can verify.

The registry covers Keeper's code. A dependency verifies its own behavior in
its own tests: signet decodes and encodes each network's transactions, and
Anvil implements the protocol rounds, proofs and constant-time arithmetic.
Keeper's guarantee is how it uses them, for example that the policy and the
signer read the same bytes.

Keep `covered` when existing evidence shows the same control enforces the claim
in the new case. If a new threat reveals a case within the claim without
evidence, change `covered` to `partial`. A threat outside the claim leaves its
status unchanged. Record a confirmed violation as a defect and remove
`covered` until it is fixed.

## Coverage of the code

Each production file is in the scope of at least one guarantee, or is listed
under `support` with the reason it has no guarantee of its own. Test
fixtures, test-only modules and generated code are counted only through the
guarantees that rely on them, such as the artifact isolation guarantee for
failure injection.

A file outside every scope is code whose correctness nobody has claimed or
checked. It is either assigned to a guarantee or explicitly marked `support`.

## Coverage of the tests

Every unit, functional, property, or fuzz test case is referenced by its class
or method from at least one guarantee. When no guarantee references a
test, the test either protects a property missing from the registry, which is
then added, or protects nothing and is removed. Test fixtures, data classes and
helpers without test cases are not counted. Load and performance tests are
referenced by the guarantees whose bounds they measure.

## Withdrawn code

Code scheduled for removal is listed under `withdrawn` with its scope, its tests,
and the reason. It has no guarantee: its files and tests are reported
separately from coverage, and its gaps are not closed. Withdrawn code is not
supported or recommended, and the entry is deleted together with the code.

## Auditing with the registry

The registry splits an audit into independent units.

**Guarantee audit.** For one entry, read the claim, the code in `scope` and the
referenced tests. Confirm that the enforcement point is reached on every entrance,
that no step excluded by the claim runs before it, that the evidence asserts the
claim rather than a neighboring property, and that the stated gaps are complete.
Report confirmed defects, unverified statements, and missing evidence separately.

**Change audit.** Map the changed files to the entries whose `scope` matches them
and audit those entries. A change to a file outside every scope is a coverage
defect and is resolved before the change is accepted.

**Full audit.** Run the guarantee audit for every entry and check coverage of the
code. Each entry is audited on its own.

## Changing the registry

- A new feature adds or extends entries in the same change as the code.
- A claim may be strengthened. Weakening or removing a claim requires an explicit
  decision recorded in the change description and a matching threat model update.
- A gap is closed by adding evidence and changing the status, never by deleting
  the gap text alone.
- When documentation contradicts the code, the entry records the contradiction
  under `drift` until the documentation or the code is fixed.
