## ADDED Requirements

### Requirement: Blood fact identity

Blood SHALL preserve immutable source references, a single canonical authority per fact, distinct missingness states and separate source and compiler certainty.

#### Scenario: Source assertion

- GIVEN a monitor observation asserting certainty
- WHEN normalization produces a canonical value
- THEN compiler certainty remains UNRESOLVED and the assertion and source references survive

#### Scenario: Missingness

- GIVEN assessed absence and an unassessed value
- WHEN the canonical model is inspected
- THEN MISSING and NOT_ASSESSED remain distinct even if rendering collapses other states
