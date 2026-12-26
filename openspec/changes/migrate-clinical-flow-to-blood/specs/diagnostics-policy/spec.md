## ADDED Requirements

### Requirement: Blood D7 and diagnostic equivalence

Blood MUST use only owner-provided terms or explicitly documented deferral, never infer permission from absence. It SHALL reproduce ordered diagnostic bytes and paths.

#### Scenario: Invalid explicit seed

- GIVEN readable INPUT and an explicit seed fault handled as UNRESOLVED_POLICY
- WHEN policy resolution runs
- THEN exit 2 precedes compilation without fallback or document writes

#### Scenario: Diagnostic boundary

- GIVEN a synthetic U+31350 diagnostic on CPython 3.12 and policy nesting cases on 3.11 and 3.12
- WHEN each case is compared to its pinned oracle
- THEN stderr bytes and exit MUST agree, including exit 70 for escaping RecursionError

#### Scenario: Missing option is not a decision

- GIVEN no policy flag and no applicable durable deferral
- WHEN policy resolution is requested
- THEN an empty policy MUST NOT be inferred and any reference mismatch blocks parity
