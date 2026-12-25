# Experimental Blood R1 integration

This package is an **unverified experimental candidate** for the R1 structured input contract, not an implementation approved for clinical use. The Python compiler remains the production reference; all existing verification and migration gates remain unchanged.

The candidate joins the native pilots into one Blood 0.0.23 package. It consumes structured feed bytes, validates and normalizes typed facts, preserves declared certainty separately, resolves admissibility and provenance, selects document references, renders and independently lints the complete document before publication. It uses no Python subprocess as its implementation. The Python interpreters in CI run only the reference/differential harness.

## Scope and evidence

- Original Python oracle: `d46de752c3227d4aaa6c6a09c53c9d614f8822a2`.
- Hardened Python oracle: `36bb1df7096f2e68c3446c0943142d3d2fe90f1f`.
- Upstream Blood 0.0.23: the official Linux x86_64 archive is verified by SHA-256 in the experimental CI workflow.
- `source-manifest.json` binds the exact candidate source and two test harnesses.
- `differential_current.py` compares real exit codes, stdout, stderr and file effects for 94 synthetic cases on both Python versions; it requires an actual native ELF as candidate.
- `portable-contract-proposal.md` and `portable-goldens.json` specify the owner-selected experimental portable contract and independent literal expected bytes. They do not modify the authoritative OpenSpec record.
- `portable_parity.py` retains all historical strict comparisons and requires 83 unadjudicated historical cases unchanged, 11 adjudicated literal goldens and 21 portable extensions.
- `publication_trace.py` exercises 14 existing native publication/fault scenarios plus six additional portable input/seed rejection scenarios; no real data.

The prior component pilots are source references, not claims of complete migration or runtime approval. The existing source oracle and clinical contract are not modified by this experiment.

## Verification and restrictions

Run Blood test, check, lint and build; compare both Python 3.11 and 3.12 on the pinned references; run publication fault tests on Linux. The dedicated workflow runs only for the same-repository experimental PR branch, has read-only permissions, and stores synthetic evidence.

Prior native revision `138d9b231b5cf69b66e9dd1ca36be6469da830f9` passed check, 18/18 tests, lint, actual ELF build and 14/14 native publication scenarios. Historical comparison matched 85/94 cases on both observed interpreters. RED on unchanged native revision through experimental head `0a5caca619031bd913cee37df45875c4d7378ab0`, [run 51807610239](https://github.com/fegome90-cmd/compilador_clinico/actions/runs/51807610239): both matrices preserved 83/83 unadjudicated cases, passed 2/11 adjudicated and 12/21 extension goldens, and failed exactly 18 new portable cases (depth/no-seed). The unchanged reference comparison retained 17 hardening divergences and zero reference failures; all 20 native publication trace cases passed. GREEN ([run 51808113553](https://github.com/fegome90-cmd/compilador_clinico/actions/runs/51808113553), head `8dc5a8b02f96da77a997780c851ac86204f07682`): both matrices passed check, 21/21 tests, lint, ELF build and 115/115 portable cases with zero reference or portable failures; the 20 publication trace scenarios passed. The independent help acceptance is separate from those counts and confirms that help advertises the required explicit seed and never presents structural validation as clinical approval. The owner selected a portable 16-container resource bound, fixed diagnostic representation and explicit seed only; the historical Python deferral is **not** transferred to Blood. Of the 85 previously shared exact cases, two depth-988 cases now deliberately use the approved limit diagnostic, leaving 83 unchanged and 11 explicitly adjudicated historical cases. Production Python and its OpenSpec decisions remain unchanged; this package cannot authorize clinical use or deployment.
