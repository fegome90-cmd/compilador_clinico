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

#### Scenario: Empty survivors after handled errors

- GIVEN resolved policy and a contract error leaving no surviving facts
- WHEN selection runs on the empty set
- THEN both INPUT_CONTRACT_ERROR and DOCUMENT_SELECTION_ERROR are retained, exit is 3 and rendering MUST NOT start

#### Scenario: Python scaffold gate remains independent

- GIVEN the final Python passes, linter, renderers and adapters trees
- WHEN the recursive zero-byte file inventory is evaluated
- THEN an unknown count or any empty file without a recorded design exception MUST block acceptance regardless of Blood results
