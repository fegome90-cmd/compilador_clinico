# D7 seed adapter

`policy_seed.resolve(Option<str>)` accepts a POSIX path or explicit absence.
Only absence returns the cited owner deferral. A file must contain exactly
one key, `terms`, with a nonempty list of nonempty strings. The last value
for a repeated key wins. Validation reports the first bad index before
deduplication. Successful terms are sorted, distinct UTF-8 strings, without
trimming or Unicode normalization.

Failures carry a typed fault and diagnostic detail, never a partial policy.
`record_json.decode_detailed` exposes syntax reasons and byte offsets from
the same parser as `decode`; the adapter counts Unicode characters after
universal newline conversion. Decoder limits and unpaired term surrogates
fail closed, not necessarily as in Python. Other malformed JSON, unusual OS
errors and nonprinting Unicode path characters may differ in diagnostic text.

From this directory with Blood 0.0.23 and CPython 3.11:

    blood check && blood test && blood lint
    python3 test_json.py -v
    PYTHONPATH=../src python3 test_policy.py -v

The test builds a separate probe. It compares resolved terms or citation
against the Python adapter and rejected seeds against the Python CLI
(exit 2, empty stdout, exact stderr). No feed processing, veto matching or
production CLI integration is exercised by the Blood probe.
