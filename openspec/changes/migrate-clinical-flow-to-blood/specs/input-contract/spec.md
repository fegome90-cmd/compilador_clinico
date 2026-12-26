## ADDED Requirements

### Requirement: Blood structured boundary

Blood MUST enforce the frozen structured JSONL contract, UTF-8 decoding, record numbering, field bounds and types without widening acceptance.

#### Scenario: Malformed feed

- GIVEN invalid UTF-8 or a disallowed key
- WHEN the feed is processed
- THEN the reference rejection and location are preserved without a document

#### Scenario: Depth boundary

- GIVEN nested clinical values immediately below, at and beyond the measured Python boundary
- WHEN the same bytes are compared
- THEN any difference in outcome or diagnostic blocks parity; no arbitrary depth cutoff qualifies
