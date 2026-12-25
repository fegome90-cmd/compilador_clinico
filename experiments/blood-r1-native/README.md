# Experimental Blood R1 integration

This package is an **unverified experimental candidate** for the R1 structured input contract, not an implementation approved for clinical use. The Python compiler remains the production reference; all existing verification and migration gates remain unchanged.

The candidate joins the native pilots into one Blood 0.0.23 package. It consumes structured feed bytes, validates and normalizes typed facts, preserves declared certainty separately, resolves admissibility and provenance, selects document references, renders and independently lints the complete document before publication. It uses no Python subprocess as its implementation. The Python interpreters in CI run only the reference/differential harness.

## Scope and evidence

- Original Python oracle: `d46de752c3227d4aaa6c6a09c53c9d614f8822a2`.
- Hardened Python oracle: `36bb1df7096f2e68c3446c0943142d3d2fe90f1f`.
- Upstream Blood 0.0.23: the official Linux x86_64 archive is verified by SHA-256 in the experimental CI workflow.
- `source-manifest.json` binds the exact candidate source and two test harnesses.
- `differential_current.py` compares real exit codes, stdout, stderr and file effects for 94 synthetic cases on both Python versions; it requires an actual native ELF as candidate.
- `publication_trace.py` exercises native publication and failure injection using synthetic fixtures only. It is not an exact parity assertion for dynamic OS error messages.

The prior component pilots are source references, not claims of complete migration or runtime approval. The existing source oracle and clinical contract are not modified by this experiment.

## Verification and restrictions

Run Blood test, check, lint and build; compare both Python 3.11 and 3.12 on the pinned references; run publication fault tests on Linux. The dedicated workflow runs only for the same-repository experimental PR branch, has read-only permissions, and stores synthetic evidence.

All native results are pending the first actual build. Known open issues include interpreter-specific Unicode repr, decoder recursion and argparse differences, and mapped operating-system errors. The experimental candidate requires an explicit seed; the historical Python D7 deferral is **not** presumed authorized for the Blood implementation. The strict harness retains the no-seed case and other differences: it does not select an authoritative interpreter or make a failing case pass by changing the oracle. No change to the existing production implementation, OpenSpec phases, or clinical policy is authorized by this package.
