## ADDED Requirements

### Requirement: Blood fact identity

Blood SHALL preserve immutable source references, a single canonical authority per fact, distinct missingness states and separate source and compiler certainty.

#### Scenario: Source assertion

- GIVEN a monitor observation asserting certainty
- WHEN normalization produces a canonical value
- THEN compiler certainty remains UNRESOLVED and the assertion and source references survive

#### Scenario: Missingness

- GIVEN separate cases for MISSING, NOT_APPLICABLE, UNKNOWN and NOT_ASSESSED
- WHEN the canonical model is inspected
- THEN all four states and their reference lineage remain distinguishable even when displayed values coincide
