## ADDED Requirements

### Requirement: Blood CLI isolation and publication

The separate Blood CLI MUST run without Python and match reference status, stdout, stderr and destination bytes. Rejection MUST NOT attempt document writes, including temporary output.

#### Scenario: Native success

- GIVEN valid JSONL and no Python runtime available
- WHEN compile succeeds
- THEN exit 0 emits exact bytes on stdout only or atomically replaces the requested file with empty stdout

#### Scenario: Rejected input

- GIVEN a rejected case with absent and pre-existing output targets in separate runs
- WHEN file operations and streams are observed
- THEN stdout is empty, no output write occurs, absence or original bytes persist and the nonzero code and stderr match Python
