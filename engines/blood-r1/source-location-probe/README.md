# Disposable Blood source-location calibration (Route A)

This isolated draft tests only a one-line, synthetic short-circuit fixture. It is **not** an activation proposal, distribution, clinical test, source coverage percentage, or replacement for PR #27. No clinical data, production execution, default engine, Python source, required checks, archived policy, or existing migration approvals change.

## Frozen source

- Blood v0.0.23 upstream `anomalyco/blood@f3fc22cb0beab5bef698feaf274a7d472deb61af`, tree `1837bf45c5913f4dbf947c8503bcf0dd1540f6aa`, MIT (Anomaly). `route-a.patch` is a two-file **experimental** patch, based on that source, never applied to official upstream outside the temporary runner. It carries the existing UnitSource/LocateMode machinery into bankless export. No new source identity schema. `--symbols` is supported for export; `--lto`, `--opt`, `--strip-blame` are not.
- Exact official Linux x86_64 archives: v0.0.23 SHA256 `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`, v0.0.22 source seed SHA256 `f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b` (pinned upstream release seed). This job verifies the public immutable asset and uses the reviewed upstream bootstrap closure in fresh runner scratch. No tool installation in other environments.
- `probe.py` and `counter.c` are unchanged private-to-test copies of the repo's PR #27 reviewed experimental helpers at `e6ce3a70ab8d95f7e48ef64ece5072feaf9ad478` (Git blobs `343f909ae6ec495257ea73c0685b70279a814e81` and `9964816645743b15d4eb1bd39872a369e63b4b30`). They are never linked into an official clinical compiler. No dependence on unmerged PR #27.
- `fixture/known-answer.json` is independently specified before execution. Source A is `a`; source B is `rhs(b, mut hits)` on the same line. Input 00 returns `0:0\n`; 11 returns `1:1\n`; 10 returns `0:1\n`; 01 returns `0:0\n`. This distinguishes evaluated false from not evaluated. Literal partial suites have 3/4, 1/4 and 4/4 outcomes; those numbers are **expectations**, not measured source coverage.

## Experiment and limits

GitHub Actions is restricted to this same-repository branch, contents read-only; no `pull_request_target`, credentials persisted, public fork, release or binary artifact. The upstream compiler checkout, compiler packages, fixture builds, IR shards, counter receipts and executable are temporary. Only the five named synthetic JSON reports may be archived.

First run real baseline fixture check/test/lint/build, all four runtime cases and both exports (no symbols and symbols). Then apply exactly the reviewed patch in a detached checkout of the pinned upstream commit, stage the pinned minimal workspace, check/lint the changed files with the older official seed, build a disposable dev compiler, create a fresh version-matched std-store in scratch, and repeat the same fixture. Plain-export source metadata must remain absent. Any compiler/fixture/toolchain failure stays a failure. No alternative toolchain, hidden retry or automatic repin.

The diagnostic scans real LLVM IR using the existing C API probe. It compares actual branch metadata at both predeclared operand start locations; does not pick branches by symbol alone, nearest line, ordinal, observed hit pattern, or fabricated source attribution. If no exact two-branch match exists, no instrumented binary is linked. Only if a strict four-label candidate is identified prior to running does the job bind the same-job raw export hashes/inventory to a test-only overlay; require pinned bootstrap, closed flat fixture export, repeat the exact inventory, measure per-input actual counter bytes and compare behavior and per-label outcome sets to the literal goldens. IR branch polarity is **not** automatically source polarity; matching counters establish a correlation, not a semantic source map. In all cases `source_coverage_gate=BLOCKED_UNVERIFIED_SOURCE_MAPPING`. Valid diagnostic completion remains `DIAGNOSTIC_ONLY_STOP_A`. If the located route has only inherited, missing, conflated or accidentally coincident debug metadata, stop. If location correlation is possible, report it separately and still require explicit source condition/outcome identity to certify source coverage. No 95% source gate is relaxed.

The next different design, not implemented here, is to preserve source condition identity at `check/pattern/refutable.blood` leaf paths before `v_branch` (original expression is available), distinguish eligible source leaves from generated branches, and maintain explicit outcome identities through CFG/BIR optimization or instrument before loss. This must be reviewed separately; no source denominator inferred from the fixture.

Sources:
- [Upstream driver export vs normal locate](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/drive/qv2/artifacts.blood#L1118-L1155).
- [Existing emitter source attachment](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/emit/build.blood#L512-L519).
- [Compiler workflow self-build](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/docs/compiler-workflow.md#L21-L54).
- [Short-circuit condition lowering](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/check/pattern/refutable.blood#L326-L356).
- [BIR branch discards term_span](https://github.com/anomalyco/blood/blob/f3fc22cb0beab5bef698feaf274a7d472deb61af/compiler/cfg/emit_bir/blocks.blood#L259-L265).
- [LLVM coverage mapping region](https://llvm.org/docs/CoverageMappingFormat.html#mapping-region).

No code from this draft is intended for clinical or released use.
