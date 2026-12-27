# Blood R1: proposed integration, preactivation only

This directory proposes packaging a separately invoked native R1 candidate.
It is **not** the official clinical runtime, a release, installation, activation,
or evidence that migration phases were approved. Canonical `clinical-compiler`
remains the untouched Python entry point and the selected default/backup.
No `--engine` option, PATH replacement, wrapper, routing by failure, or automatic
fallback is added. R1 covers its existing two-field structured input/contract,
not unrestricted nursing notes or the broader OKF corpus.

## Anchors and contract

- Canonical Python source: 6bd3407724a76ffb30be891b9e6759911c769186, strict A (#30 squash); main be29ea42e2496cb5908e6024d07fbe9f43998065 preserves those source bytes.
  Reject every valid repeated identity; no winner or replay deduction.
- Reviewed native source: the #35 Unicode diagnostic-only correction at 8a41126b40da38d1414048fefa8cbe0987d4f9c2.
  Reviewed root tree is c01f07fbf20bbfa89ece88c04bf86085e7175c1f; the same 19 Blood source paths remain.
  #25, #26 and #31/#34 remain historical, scoped evidence, not current runtime authority.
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
  Historical #31 run 51994828767 qualified the previous ELF (29a94fe3eb52ae44a98796c4aa218e19be5f664a3d1fa085b1c474316eba8ca4).
  #35 scratch qualification run 52016801743 independently verified the one Unicode
  diagnostic-only correction: focal 1/1, source 263/263, historical CLI 15+15,
  portable 115 and strict-A 63 per pinned interpreter, publication 20, help 4.
  Observed ELF is 612768 bytes, SHA-256 7083b698d7fd2a2f11dd3e1bf23ffbf46739fe79c33c6ee763129f9c93b75caa.
  Qualification receipt SHA-256 d8a8efdc412ac2fbce93f7bc30fadc477842866ff4dcb5ebb6834164bf77711d.
  Staging was not run in that experiment; separately authorized CI must rebuild and
  match this digest, validate source provenance and exercise explicit staging. No automatic repin.

## Boundary and distribution

A proposal-only staging CI independently rebuilds the exact qualified source on
Ubuntu 24.04/Linux x86_64 with the pinned toolchain and requires the measured ELF
identity before creating a version-bound two-member uncompressed USTAR archive
(`clinical-compiler-blood`, `manifest.json`) in private runner scratch. It verifies
canonical archive bytes, the staged ELF and manifest, control-plane regressions,
and 14 explicit-engine smoke cases per pinned Python interpreter. Two isolated
jobs must match binary, archive and manifest digests. Only bounded receipt JSON
is uploaded with 14-day retention; no executable, archive or raw logs leave CI.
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

Previous #26 and #31/#34 evidence is historical. #35 qualified the revised
Unicode diagnostic repr only; no accepted document glyph, selection, identity,
or Python contract changed. Existing behavior gates ran on the exact measured
ELF in run 52016801743. Reuse that evidence only if both independent staging
builds reproduce its exact SHA-256 and source inventory. Staging must still
pass the 15 structural artifact tests and 14 explicit-selection smoke cases per
matrix, and compare canonical archive/manifest receipts. No clinical approval,
activation or source coverage claim follows from a staging PASS. The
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
