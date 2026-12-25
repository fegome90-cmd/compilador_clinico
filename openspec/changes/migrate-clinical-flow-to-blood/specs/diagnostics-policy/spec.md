## ADDED Requirements

### Requirement: Blood D7 and diagnostic equivalence

Blood MUST use only owner-provided terms or explicitly documented deferral, never infer permission from absence. It SHALL reproduce ordered diagnostic bytes and paths.

#### Scenario: Invalid explicit seed

- GIVEN an unreadable, malformed or excessively nested explicit policy rejected by Python
- WHEN policy resolution runs
- THEN exit 2 precedes compilation without fallback or document writes

#### Scenario: Diagnostic boundary

- GIVEN a synthetic diagnostic containing U+31350 and policy inputs around the Python nesting boundary
- WHEN each case is replayed against Python 3.12
- THEN stderr bytes and exit must agree for each case; disagreement blocks acceptance
