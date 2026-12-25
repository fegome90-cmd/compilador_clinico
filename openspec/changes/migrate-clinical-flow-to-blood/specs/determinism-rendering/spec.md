## ADDED Requirements

### Requirement: Blood byte identity

Blood SHALL sort by codepoint (field_id, clinical_fact_id), preserve numeric glyphs and emit only independently linted UTF-8 LF bytes.

#### Scenario: Equivalent facts

- GIVEN permutations of the same admissible fact set including integer and binary64 values
- WHEN each document is compared without normalization
- THEN all bytes including final line endings match the Python golden

#### Scenario: Invalid render

- GIVEN a corrupted document buffer
- WHEN independent lint fails
- THEN no document is published and the lint diagnostic is returned
