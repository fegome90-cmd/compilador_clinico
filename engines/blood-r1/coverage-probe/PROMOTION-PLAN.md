# Route to a single official Blood R1 compiler

**Proposal and isolated lab candidate only.** No release, installation,
activation, deployment, normative decision, permission change, or replacement
of the canonical Python command is authorized by this file or a green test.

## 1. Evidence and current boundary

Main `a0553bece28b0191b1d07253dc53e33edd8b7f06`, tree
`22ed29840e72051c2be960f44adedc3573fa8365`, incorporates preactivation #26.
Canonical `clinical-compiler` still points to Python via the existing
project script. #25 provides the reviewed native R1 source
`d143172dbacbaa9c645abe3488a9cade1b2fdbf9`; #26 CI
[51813329861](https://github.com/fegome90-cmd/compilador_clinico/actions/runs/51813329861)
proved both staged matrices, 21 native tests, 115 portable cases per matrix
(83 unchanged, 11 adjudicated, 21 extensions), 20 publication fault traces,
four literal help cases and 14 explicit selection cases per matrix.
Independent builds had the same actual ELF SHA-256
`2a22197844f7d6a5ed0b5f26d7e9d21763713658a3b2d3dd5d10c3a957c32603`
and byte-identical staging tar. Canonical Python: 636 tests +23 subtests,
99.08% branch coverage, Ruff/mypy/governance/formatter green. Those are not
Blood source-branch coverage, a release, or clinical validation.

The final target is **one direct native Blood runtime**, not a perpetual
dispatcher or a product that silently selects Python on a rejection. Python
remains a separately named, version-pinned oracle/temporary rollback tool
until all applicable promotion gates succeed; do not delete it or change
its entry point in this proposal. The existing Blood executable already
emits the canonical command spelling in its literal help and diagnostics.
No change to its validated source/goldens is required to trial the command name.

## 2. Prospective governance sequence

The still-open #23
[`ec9fab53` proposal](https://github.com/fegome90-cmd/compilador_clinico/blob/ec9fab53d7d910228aa6da555e8a01937489b32d/openspec/changes/migrate-clinical-flow-to-blood/proposal.md)
explicitly says no phases activated; its
[design L15–19](https://github.com/fegome90-cmd/compilador_clinico/blob/ec9fab53d7d910228aa6da555e8a01937489b32d/openspec/changes/migrate-clinical-flow-to-blood/design.md#L15-L19)
requires independently measured Blood branch coverage >=95%, zero failed or
skipped required cases, zero unexplained differences and unknowns.
The [tasks](https://github.com/fegome90-cmd/compilador_clinico/blob/ec9fab53d7d910228aa6da555e8a01937489b32d/openspec/changes/migrate-clinical-flow-to-blood/tasks.md)
also require internal fault producers/tests (7, 9, 10), both FC-11 seams,
pre-admissibility permutation comparison and zero-byte inventory.

| Gate (in order) | Work / remaining evidence |
|---|---|
| Prospective proposal reconciliation | Update **proposed** #23 mapping to current main and `engines/blood-r1` layout, #25/#26 evidence, owner's portable/explicit-seed design and single-engine end state. Do not retrospectively activate any work or rewrite frozen archive/D7. Verify both OpenSpec and shared Engram copies by digest, independent audit and owner record. |
| PHASE_0 | Separately authorize read-only fresh baseline, protected-source inventory and input/seed dossiers. Require durable applicable formal record selecting the existing structured R1 JSONL contract, explicit nonempty seed and continuation; experimental decision is evidence, not automatic phase permission. No actual clinical seed terms. |
| PHASE_1 | Reconcile adapter/protocol, exact numeric/depth-16/Unicode rules, TYPE_ERROR producer/test and review findings. Prior native parity helps but each accepted phase has its own traceable evidence. |
| PHASE_2 | Reconcile D7 explicitly: keep historical Python behavior in oracle only, mandatory explicit seed in Blood; no hidden fallback. Review normalization, policy, provenance and pre-admissibility permutation. |
| PHASE_3 | Demonstrate deterministic bytes, FC-11 entry-role and independent corrupted-byte lint cases, canonical ordering and rejected output untouched. |
| PHASE_4 | Verify full native gate and branch coverage >=95% with independent source mapping, 21+ native tests, 115 portable cases, 20 atomic publication traces, CLI contract, candidate binary/control-plane parity, target platform, reproducibility and review. No silent skipping of internal error classes or missing evidence. |
| Separate promotion | Owner reviews new native command/artifact/version, target platform and trusted provenance; only then authorize separate cutover PR, merge, release/install and deployment/use individually. |

No phase is authorized by this document, test candidate, owner approval of
general direction, or review GO. Spec/archives/required CI/Python remain
unchanged. The broader full-note/OKF work is deliberately separate.

## 3. Why a real coverage tool is needed

Source inspected at Blood v0.0.23 commit
[`f3fc22cb`](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af).
The pinned CLI lists test/build/profile flags
([cli_parse.blood L83–88](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/drive/cli_parse.blood#L83-L88)):
there is `--fuzz`, `--trace`, `--emit ir`, `--symbols`, `--pgo` but no documented
source-coverage flag. The VM's
[eval/coverage.blood L1–14](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/eval/coverage.blood#L1-L14)
is a hashed 64 KiB AFL-style fuzz feedback map, not an enumerable,
collision-free source branch denominator. `blood profile --profdata`
reports execution counts, not source branch coverage
([profdata.blood L1–12](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/drive/profile/profdata.blood#L1-L12)).
Clang's [source-based coverage](https://clang.llvm.org/docs/SourceBasedCodeCoverage.html)
requires frontend coverage mappings; adding profiling flags to already
emitted LLVM IR does not establish them. PGO count or sampling percentages,
fuzz-map population, number of tests and Python coverage are not replacements.

Use Blood's documented
[IR export](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/emit/emit_ir.blood#L1-L38):
textual shards, manifest and Clang-only bootstrap. The new **test-only**
probe uses the LLVM C API to instrument original IR conditional `br` true/false
outcomes and each `switch` case/default separately before code generation.
An integer ID per outcome is collision-free; identical label destinations
still count separate switch arms. Record only IDs and binary hit receipts,
not input, output or clinical text. Unknown/unattributed or unsupported
multi-successor terminators and unobserved source files are visible.
The emitted-IR numerator and denominator are explicit; untouched source
branches optimized into `select`, optimized-away branches, inlining,
generated checks or missing debug metadata can invalidate a source mapping.

**No IR percentage, even 100%, clears the native source-branch gate.**
Independently enumerate semantic decisions in all 16 production source files,
including short-circuit, match alternatives, loops, failure propagation and
error exits. Reconcile them to the native compiler's stable source origins
before certifying source branch coverage. Record exact source hashes,
decisions, outcomes, attribution, unknowns, reason for compiler-generated
branches and independently confirmed equivalence to the uninstrumented ELF.
Capture the existing unit-suite branches as well as CLI paths; an executable
export alone is not proof of the denominator for all source. If the lowering
does not preserve a usable one-to-one map, retain BLOCKED: obtain or implement
a source/BIR-level coverage mapping upstream, or a rigorously reviewed
equivalent source-site instrumenter. No invented denominator, dropping hard
to reach branches, lowering threshold, or declaring clinical readiness.

The probe's `source_coverage_gate` intentionally cannot become PASS. It is
the first actionable diagnostic tool to locate gaps; separate reviewed source
attribution is required before a gate implementation or promotion.

## 4. Isolated work prepared now

- `probe.py`: actual LLVM branch/switch instrumentation and inventory,
  explicit shared library/major, bounded and verified IR; no library
  discovery or clinical runtime dependency.
- `prepare.py`: verifies the exact compiler binary against the digest from
  the trusted, official archive extraction step, then invokes ONLY its pinned
  IR-export command in a fresh CI-controlled directory. No arbitrary supplied
  scripts/IR. It binds the complete original export tree, source pins, all
  shards, manifest, job identity and exact upstream bootstrap bytes.
  `link_probe.py`: test-only rebuild using that exact current-job inventory
  digest, independently pinned upstream bootstrap (reconstructed static
  POSIX script bytes, 1384B SHA-256
  `98f0e1a47e1cb1490a37f6cc77199947510734f1024ec1291f405babf6836f5b`,
  from v0.0.23 emitter and literal-dollar parser test; actual exporter must
  match or stop). It refuses changed export members before any link process.
  The link emits a canonical receipt binding original inventory SHA, exact
  measured ELF SHA/length, metric, denominator, source/bootstrap/manifest,
  full export through inventory, counter source, reviewed head and same-job
  repository/run/attempt/job/nonce. No install/run. `counter.c` writes only fixed-size private outcome
  receipts; failure 125 is a measurement failure, **not** a clinical code.
  No counter linked into distributed product.
- `collect.py`: requires the externally obtained, trusted current-job link
  receipt digest and exact receipt before launching **any** synthetic process.
  Strict JSON, canonical integer edge IDs (never bool), exact metric, outcomes,
  file SHA and same-job bindings reject mixed equal-count artifacts. 115
  existing synthetic cases x stdout/existing/absent = 345 exact observational
  comparisons between verified native and instrumented ELF; reports uncovered
  IR outcomes and unknown source mapping. Not a source gate. Existing
  non-instrumented trace suite remains separate (instrumentation adds
  measurement file writes, not clinical behavior).
- `supplemental-boundaries.blood.fixture`: four additional proposed
  internal-boundary tests (isolated provenance code 7, renderer code 9,
  FC-11 entry role code 10 and independent damaged document lint). They
  live outside the pinned native source tree. Compile/run only in a
  disposable copy after authorization. These are identified static gaps
  against #23, not measured uncovered branches, and remain NOT_VERIFIED
  until actual Blood tests execute. Existing 21 native tests stay intact.
- `../promotion_trial.py`: verifies exact staged ELF and copies it under
  canonical basename `clinical-compiler` in a private temp dir, changes
  only the synthetic child process PATH, tests literal help/compile,
  and reuses existing 14 separate explicit selection smoke cases. Direct
  native file, not a wrapper or permanent fallback. No release/install.

Local actual calibration: LLVM17 and LLVM19 present in cloud (verified
versions from LLVM C API), but Blood, Clang 18, opt and llvm-cov absent.
Synthetic IR fixture was JIT executed; additionally the instrumented
object was emitted by LLVM, linked with the real C receipt callback by GCC,
and executed. Two inputs hit exactly 3/5 outcomes, all four hit 5/5, returns
and streams remain unchanged. Unknown IDs/metadata, wrong/missing/colliding
receipts and synthetic canonical-path wrong SHA/mode/overwrite/cleanup
are verified. No Blood candidate executed locally; do not count calibration
as clinical or product coverage.

## 5. Next separately authorized isolated CI job (not a required gate)

Start from exact current main and source pins; branch restricted to the
owner's repo and exact proposed branch `integration/blood-r1-promotion-probe`, job
`native-coverage-probe`, `pull_request` (never
`pull_request_target`), contents:read, pinned checkout without credentials,
pinned official toolchain archive SHA from #26, no private data, releases,
deployment or permissions changes. Keep required workflows unchanged.

1. Repeat actual #26 check/test/lint/build, exact reviewed binary SHA
   and pack/verify/stage, both interpreter matrices and canonical Python CI.
2. Require preinstalled Clang and matching LLVM shared library. Verify
   versions and explicit paths (prefer 18 as in #26); run calibration with
   `R1_COV_LLVM_LIBRARY`, `R1_COV_LLVM_MAJOR`, `R1_COV_TEST_CC` set to
   reviewed local paths. If unavailable or IR/debug capabilities conflict,
   stop BLOCKED; no implicit download/install or version switch.
3. The trusted job sets `R1_COV_REVIEWED_HEAD` from its independently
   verified exact checked-out PR head and `R1_COV_JOB_NONCE` to a fresh
   32-character random hex job nonce. Repository/head ref/job/run/attempt
   and event metadata must match the closed allowed CI scope. This context
   is evidence, not a signature; a forged environment or self-supplied
   digest is not an authorized provenance claim. Verify and extract the
   official toolchain archive with the pinned #26 SHA, then obtain its
   compiler executable path and digest from that trusted extraction.

   Run `prepare.py --llvm-library "$LLVM_LIB" --llvm-major "$LLVM_MAJOR" --blood "$VERIFIED_BLOOD" --expected-blood-sha256 "$BLOOD_EXTRACTED_SHA256" --clang "$CLANG_18" --ir "$RUNNER_TEMP/r1-original-ir" --output "$RUNNER_TEMP/r1-instrumented-ir"`.
   It invokes `blood build --emit ir --symbols -o <fresh>`
   directly only after gates/pins are checked. Actual CI run 51820477740
   rejected --lto even 'off'; the pinned
   [CLI parser L626–637](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/drive/cli_parse.blood#L626-L637)
   rejects both --lto and --opt on plain IR export. The exporter supplies
   its own portable Release configuration (LTO/PGO off, O3 where applicable,
   [emit_ir.blood L249–290](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/emit/emit_ir.blood#L249-L290)).
   This is emitted IR, not a verified unoptimized source branch inventory.
   It records hashes and refuses
   an already present export directory. CI captures **its trusted step
   output** `inventory_sha256` (not a digest supplied with an arbitrary
   file). Then run
   `link_probe.py --ir "$RUNNER_TEMP/r1-original-ir" --instrumented-shards "$RUNNER_TEMP/r1-instrumented-ir" --expected-inventory-sha256 "$PREPARE_INVENTORY_SHA256" --work-dir "$RUNNER_TEMP/r1-ir-probe-build" --clang "$CLANG_18"`.
   Link uses the exact pinned compiler-generated POSIX script from the
   verified fresh export, checks the complete export file inventory before
   running, then records `link_receipt_sha256` and path as trusted same-job
   outputs. Capture those from the link step and invoke
   `collect.py --candidate "$STAGED_BLOOD" --instrumented "$RUNNER_TEMP/r1-ir-probe-build/blood0" --inventory "$RUNNER_TEMP/r1-instrumented-ir/inventory.json" --link-receipt "$LINK_RECEIPT_PATH" --expected-link-receipt-sha256 "$LINK_RECEIPT_SHA256" --report "$RUNNER_TEMP/r1-coverage-probe.json"`.
   Only job-owned, nonmutable scratch by trusted processes; no cross-run
   reuse, user-supplied files, downloaded artifacts or untrusted bootstrap
   input. A receipt digest is an integrity link against the separately
   trusted job; this tool does not authenticate arbitrary provenance.
   Compare exact observable bytes, exit and file effects to the verified
   staged original ELF. Any mismatch, missing receipt, module rejection or
   attribution gap stays a blocker. A static pin mismatch on the first
   actual compiler export blocks; never auto-repin.
4. Run proposed four boundary tests in a separate ephemeral source copy,
   not the frozen release build. Retain prior tests, independently compare
   outcomes, derive targeted tests from actual uncovered inventory.
5. Run `promotion_trial.py --staged "$STAGED_BLOOD" --python-official "$GITHUB_WORKSPACE/.venv/bin/clinical-compiler"`
   under the same synthetic CI, after pinned staging and official CLI
   references; require two bare canonical-name cases and 14 explicit
   engine-selection cases. Both builds must retain the original Python
   CLI and its official CI. This proves name-level migration readiness,
   not cutover or installation.
6. Independent reviewer examines raw per-source attribution and all
   unknowns, instrumented/binary and reference receipts, tests, candidate
   SHA, coverage mapping and exact observations. Archive only synthetic
   diagnostic evidence, never the instrumented executable for distribution.

## 6. Final cutover and rollback design

After governance and source-coverage criteria, a **separate authorized**
cutover change packages the genuine native ELF as `clinical-compiler`
using a new, explicitly versioned native distribution. No Python launch
wrapper, runtime Python dependency, PATH auto-discovery of alternatives
or automatic fallback. Retire/rename the official Python console-script
registration only in that approved cutover, keeping the exact prior
Python package available as a temporary explicit oracle/rollback for a
new invocation. Eventually retire Python's runtime entrypoint under
independent approval; retain reproducible historical evidence and oracle
until parity and release acceptance no longer require it. Separate cleanup
must not erase archived approvals or historical synthetic fixtures.

Manifest must bind source/tree/commit, exact compiler/toolchain checksums,
binary hash/target/platform, contract version, tested CI run and immutable
reviewed release provenance. SHA-256 verifies integrity against a separately
trusted receipt, not authenticity by itself. Before distributing, choose and
approve the provenance mechanism (e.g. signed release/attestation with
separate least-privilege authorization); no OIDC or publish permission is
added to this candidate. Review exact artifact, installation location and
collision/rollback plan; no system-wide or implicit PATH changes.

Native product evidence currently Linux x86_64 only. Official
[Blood v0.0.23 release](https://github.com/anomalyco/blood/releases/tag/v0.0.23)
offers Linux x86_64 (SHA `22bc7b48…`), Linux arm64
(`d91624e0…`), macOS arm64 (`f211878a…`) and Windows x86_64
(`5db3eb5c…`) compiler assets. This proves upstream tool availability,
not our product CLI, atomic filesystem semantics, Apple signing or
platform coverage. Owner must choose supported target before official
distribution; macOS requires separately verified actual native CI, not
copying an ELF or assuming Windows/ARM compatibility.

On invalid policy/input, missing or tampered binary, or filesystem
failure, stop. An exit 70 can occur after rename and output may already
exist. Never retry automatically or invoke Python on the same request.
Manual rollback means a reviewed fresh invocation with explicit chosen
previous version/destination after inspecting publication state. Restore
existing default only after separate authorized rollback, not by a hidden
dispatcher. Clinical launch, usage and data remain outside this proposal.
