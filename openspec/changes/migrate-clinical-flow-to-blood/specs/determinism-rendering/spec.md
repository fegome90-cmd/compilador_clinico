## ADDED Requirements

### Requirement: Blood byte identity

Blood SHALL sort by codepoint (field_id, clinical_fact_id), preserve numeric glyphs and emit only independently linted UTF-8 LF bytes.

#### Scenario: Equivalent facts

- GIVEN permutations of equivalent validated fact sets including integer and binary64 values
- WHEN each ordering is normalized and compiled and outputs are compared byte for byte
- THEN canonical facts, provenance, source references, conflict messages, diagnostics and rendered bytes are invariant and match Python

#### Scenario: Validated conflicts before admissibility

- GIVEN permutations of the same validated set with conflicting equal-authority readings
- WHEN normalization quarantines those facts before admissibility
- THEN SEMANTIC_AMBIGUITY_BLOCK, conflict text, provenance, references, surviving canonical facts and all accumulated diagnostics MUST match across permutations and Python, with no document in any run

#### Scenario: Fresh process stability

- GIVEN a fixture with committed golden bytes and SHA-256
- WHEN each implementation compiles it in two independent clean processes
- THEN every document and digest MUST match the committed bytes and hash including final line endings

#### Scenario: Invalid entry role

- GIVEN injected entries with presentation roles outside the mode's allowed set
- WHEN the renderer checks roles before serialization
- THEN it MUST report LINT_FAILURE per invalid entry in order without emitting a buffer

#### Scenario: Invalid render

- GIVEN a corrupted document buffer
- WHEN independent lint fails
- THEN no document is published and the lint diagnostic is returned
