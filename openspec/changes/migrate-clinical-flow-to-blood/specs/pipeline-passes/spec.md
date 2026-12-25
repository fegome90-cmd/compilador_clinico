## ADDED Requirements

### Requirement: Blood ordered execution

Blood SHALL validate, normalize, check admissibility, select, render and independently lint in order. Provenance MUST hold across all passes.

#### Scenario: Conflicting peers

- GIVEN incompatible equal-authority readings
- WHEN normalization detects ambiguity
- THEN SEMANTIC_AMBIGUITY_BLOCK prevents publication, including partial output

#### Scenario: Lost lineage

- GIVEN a selected entry without valid source references
- WHEN provenance is checked
- THEN the broken reference blocks output rather than dropping the entry
