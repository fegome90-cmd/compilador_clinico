## ADDED Requirements

### Requirement: Blood byte identity

Blood SHALL sort by codepoint (field_id, clinical_fact_id), preserve numeric glyphs and emit only independently linted UTF-8 LF bytes.

#### Scenario: Equivalent facts

- GIVEN permutations of the same admissible fact set including integer and binary64 values
- WHEN each document is compared without normalization
- THEN canonical facts, provenance, source references, conflict messages, diagnostics and rendered bytes are invariant and match Python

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
