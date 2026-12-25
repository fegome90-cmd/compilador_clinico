# Blood R1: proposed integration, preactivation only

This directory proposes packaging a separately invoked native R1 candidate.
It is **not** the official clinical runtime, a release, installation, activation,
or evidence that migration phases were approved. Canonical `clinical-compiler`
remains the untouched Python entry point and the selected default/backup.
No `--engine` option, PATH replacement, wrapper, routing by failure, or automatic
fallback is added. R1 covers its existing two-field structured input/contract,
not unrestricted nursing notes or the broader OKF corpus.

## Anchors and contract

- Python reference: main `36bb1df7096f2e68c3446c0943142d3d2fe90f1f`.
- Reviewed candidate: draft PR #25 `d143172dbacbaa9c645abe3488a9cade1b2fdbf9`
  (source tree `3b2294305f9da182a9942bd783b62951ca460913`).
  Source, harnesses, proposal and goldens are copied byte-for-byte; see the
  pinned `source-manifest.json`. This is a snapshot, not two active engines
  maintained independently. When the owner authorizes source integration,
  retire the experimental duplicate in a separately approved change.
- Portable contract proposal: `portable-contract-proposal.md`. Explicit
  nonempty policy seed, 16 container depth, deterministic Unicode/text
  conventions, stable diagnostics and fail-closed output publication.
  Python's historical D7 deferral remains unchanged and is not transferred.
  Neither a seed file nor a successful test establishes clinical approval.
- Blood v0.0.23, upstream tag commit `f3fc22cb0beab5bef698feaf274a7d472deb61af`,
  Linux x86_64 release archive SHA-256
  `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`.
  Actual #25 binaries on two interpreter matrices had SHA-256
  `2a22197844f7d6a5ed0b5f26d7e9d21763713658a3b2d3dd5d10c3a957c32603`
  (workflow run 51808683398). Evidence artifacts were reports only, not
  executable distributions. New staging CI must rebuild and match this
  digest or fail for review; changing the pin is not an automatic remedy.

## Boundary and distribution

A proposal-only CI builds the exact reviewed source on Ubuntu 24.04/Linux
x86_64, runs native checks, and creates a version-bound two-member uncompressed
USTAR archive (`clinical-compiler-blood`, `manifest.json`). It verifies the
actual staged ELF, both Python-oracle comparisons, literal portable/help
expectations, atomic publication faults, and the explicit canonical Python
entry point. Two jobs must produce byte-identical candidate archives and
matching receipts. CI uploads are synthetic review artifacts with 14-day
retention, not executable GitHub releases, and no distribution to users.
Only Linux x86_64 has native evidence; no macOS/Windows/ARM claim.

`artifact.py` is a standard-library **offline control-plane** utility. It
requires explicit absolute paths and an independently trusted archive digest
and full integration commit. It reconstructs exact manifest and canonical tar,
checks bounded regular members, architecture, permissions, pinned bytes,
duplicates, traversal, symlinks, special/PAX entries and trailing data. It does
not extract arbitrary archive paths, spawn a process, access the network,
install, discover engines or select a fallback. It stages into a fresh
operator-owned private directory (0700; executable 0500, manifest 0400);
existing files/directories, including symlinks, are refused rather than
overwritten. On failure only its newly created objects are cleaned up.
Integrity checking is **not provenance authentication**: a digest from the
archive itself or a random sender is insufficient. An independent reviewer
must identify the exact trusted workflow/repository/head and both successful
build receipts. Archive verification does not make staging immutable against
the owner or another process of the same UID. Use a controlled directory,
reverify if content might have changed, and do not use untrusted mutable paths.

Commands for **future separately authorized synthetic lab CI/staging**, not
instructions to activate a clinical runtime:

```sh
python artifact.py verify --archive /private/candidate.tar \
  --expected-sha256 "$TRUSTED_CI_ARCHIVE_SHA256" --expected-commit "$REVIEWED_HEAD"

# /private/staging-parent is a pre-existing, owner-only 0700 directory.
python artifact.py stage --archive /private/candidate.tar \
  --expected-sha256 "$TRUSTED_CI_ARCHIVE_SHA256" --expected-commit "$REVIEWED_HEAD" \
  --stage-parent /private/staging-parent
```

Successful staging returns an explicit absolute path; no program is executed.
Only the synthetic lab may subsequently invoke that reviewed executable path
directly with its explicit seed and a separate synthetic destination.
The existing official Python command remains a separate, deliberate choice.
If Blood is missing, tampered, rejects policy/input or reports publication
failure, stop. Do not fall back on the same request. Status 70 may follow an
already successful rename; blindly retrying could overwrite a valid record.
Rollback is selecting the still-unchanged Python command for a separately
reviewed invocation and destination (no automatic deletion or execution).

## Acceptance and authority

Previous #25 evidence: 21 native tests, 115 portable cases per Python matrix
(83 unchanged +11 adjudicated +21 extensions), 20 native publication/fault
cases, four literal help cases per matrix. Historical intentional divergences
remain visible for both references. These do not certify this new integration.
Local control-plane tests use non-executable synthetic structural ELF fixtures
and must not be counted as native tests. New isolated CI must verify all those
gates using the actual rebuilt/staged ELF, 14 explicit-selection smoke cases,
two deterministic archives, and unchanged canonical Python gates. Required
Python CI (including coverage, Ruff, mypy and formatting) remains unchanged.

PR #23 and its phase proposal remain separate. No phase is activated by this
code, its tests, or a reviewer GO on preparation. PHASE_0's accepted
hash-bound OpenSpec/Engram/audit/owner records and subsequent independent
phase gates still need the existing authority. PHASE_4 integration, explicit
normative approval of the new command/artifact trust/distribution, native
branch coverage >=95% where required, and clinical validation remain separate
future gates (not established here). No change to archived approvals or active
specification, Python package/entry point, official lock, required CI or
clinical use is proposed. This candidate may be prepared and reviewed
independently; do not promote, release, deploy or merge it on technical PASS.
