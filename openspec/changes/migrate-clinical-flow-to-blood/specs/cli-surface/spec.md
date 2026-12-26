## ADDED Requirements

### Requirement: Blood CLI isolation and publication

The separate Blood CLI MUST run without Python and match reference status, stdout, stderr and destination bytes. Pre-publication rejection MUST NOT attempt document writes, including temporary output.

#### Scenario: Native success

- GIVEN valid JSONL and no Python runtime available
- WHEN compile succeeds
- THEN exit 0 emits exact bytes on stdout only or atomically replaces the requested file with empty stdout

#### Scenario: Rejected input

- GIVEN a rejected case with absent and pre-existing output targets in separate runs
- WHEN file operations and streams are observed
- THEN stdout is empty, no output write occurs, absence or original bytes persist and the nonzero code and stderr match Python

#### Scenario: Concurrent input and policy faults

- GIVEN valid arguments with unreadable INPUT and a faulty explicit seed
- WHEN the CLI reads INPUT
- THEN exit 2 reports the input error with the clinical-compiler prefix before policy resolution

#### Scenario: Temporary file sync failure

- GIVEN a clean document staged beside the destination
- WHEN file sync fails before replacement
- THEN exit 70 permits temporary write attempts but the original destination state persists

#### Scenario: Directory sync failure

- GIVEN successful atomic replacement
- WHEN parent directory sync fails
- THEN exit 70 reports an internal error with the complete replacement already visible
