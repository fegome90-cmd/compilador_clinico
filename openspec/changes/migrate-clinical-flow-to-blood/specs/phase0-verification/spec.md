## ADDED Requirements

### Requirement: Prospective Blood activation

The candidate MUST satisfy the current hash-bound gate and design restrictions independently of R1 history. Every phase SHALL require explicit authorization; prior work MUST NOT be ratified retroactively.

#### Scenario: Historical evidence only

- GIVEN merged or open pilots without a matching new record
- WHEN reuse is requested
- THEN reuse and execution remain blocked

#### Scenario: Limited phase

- GIVEN a valid independently verified PHASE_0-only record and matching evidence
- WHEN implementation is requested
- THEN only read-only baseline work is eligible and implementation remains blocked
