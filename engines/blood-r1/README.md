# Blood R1: proposed integration, preactivation only

This directory proposes packaging a separately invoked native R1 candidate.
It is **not** the official clinical runtime, a release, installation, activation,
or evidence that migration phases were approved. Canonical `clinical-compiler`
remains the untouched Python entry point and the selected default/backup.
No `--engine` option, PATH replacement, wrapper, routing by failure, or automatic
fallback is added. R1 covers its existing two-field structured input/contract,
not unrestricted nursing notes or the broader OKF corpus.

## Anchors and contract

- Current canonical Python: main 6bd3407724a76ffb30be891b9e6759911c769186, strict A (#30 squash).
  Reject every valid repeated identity; no winner or replay deduction.
- Reviewed native source: #31 d85f272ac8199e68d6204557e0b4cbd59f2e86f3, its exact 19 Blood files and
  strict-A harness. Reviewed root tree is a3a5981c18edbfa55f2e9b8468e7e58345dab784.
  #25 and #26 remain historical evidence.
- Preserve original/hardened Python references d46de752/36bb1df for the
  frozen portable corpus; pre-A main a0553bece28b0191b1d07253dc53e33edd8b7f06 for historical strict-A deltas.
  The strict-A harness reports verified #30 head 4ff910bd715a8160b2bda902a986f7aca664c4a4; CI must prove
  its source/test bytes equal current merged main.

- Portable contract proposal: `portable-contract-proposal.md`. Explicit
  nonempty policy seed, 16 container depth, deterministic Unicode/text
  conventions, stable diagnostics and fail-closed output publication.
  Python's historical D7 deferral remains unchanged and is not transferred.
  Neither a seed file nor a successful test establishes clinical approval.
- Blood v0.0.23, upstream tag commit `f3fc22cb0beab5bef698feaf274a7d472deb61af`,
  Linux x86_64 release archive SHA-256
  `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`.
  #31 run 51994828767: 26 native tests, 115 portable and 63 strict-A cases,
  same ELF (625696 bytes, SHA-256 29a94fe3eb52ae44a98796c4aa218e19be5f664a3d1fa085b1c474316eba8ca4). Verified experiment receipt SHA-256
  2b036fc2ad909c6958e5d96a9541f4dc96e95b4b1f04734d1ce70ee3a408997f. No staged archive emitted. Newly reviewed staging CI must rebuild
  and match this digest or fail for review; no automatic repin.

## Boundary and distribution

A proposal-only CI builds the exact reviewed source on Ubuntu 24.04/Linux
x86_64, runs native checks, and creates a version-bound two-member uncompressed
USTAR archive (`clinical-compiler-blood`, `manifest.json`). It verifies the
actual staged ELF, original/hardened portable comparisons and strict-A equivalence against current merged main, literal portable/help
expectations, atomic publication faults, and the explicit canonical Python
entry point. Two jobs must produce byte-identical candidate archives and
matching receipts. Only after each matrix passes, CI uploads synthetic review artifacts with 14-day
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

Previous #26 evidence is historical. #31 adds strict A to the portable
candidate, not an approved clinical runtime. New isolated CI must verify 26
native tests, 115 portable cases (83 unchanged, 11 adjudicated, 21 extensions),
63 strict-A cases (13 unchanged, 50 diagnostic changes, 22 prior successes
now rejected), 20 publication/fault cases on Python 3.12, four help and 14
explicit-selection smoke cases per matrix, and identical canonical archives.
Report receipts bind source, merged Python, and actual tested binary. The
unchanged strict-A harness retains its original #30-head reference identity;
workflow proves current merged main has identical source/test bytes. Required
Python CI and all promotion gates remain unchanged. Non-executable structural
ELF fixtures do not certify native functionality. CI checks the exact reviewed
Git root tree; unknown or inconsistent provenance fails closed.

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
