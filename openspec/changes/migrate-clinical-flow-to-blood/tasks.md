# Prospective tasks — none activated

## 0. PHASE_0 — read-only baseline and dossiers

- [ ] 0.1 Snapshot revision, tracked state, lock hash, package list and file manifest before and after. Limit evidence writes to this change's outputs/inventory/.
- [ ] 0.2 Check Python baseline tests, coverage, strict typing and lint only where possible without mutation. Compute anomalies per design.
- [ ] 0.3 Inventory pilot commits, open heads, dependencies, hygiene gaps and outstanding #14 and #17 threads. Separate historical evidence from future reuse.
- [ ] 0.4 Present input and seed-format dossiers, hygiene findings and blank decision-gate.md. Stop for owner decisions and independent review.

## 1. PHASE_1 — infrastructure and boundaries

- [ ] 1.1 Freeze the authorized structured contract and synthetic comparison matrix before adapters. Record baseline, Python versions, Blood toolchain and platform.
- [ ] 1.2 Revalidate #7 independently; add failing differential cases for feed nesting, policy nesting and U+31350 against Python 3.12.
- [ ] 1.3 Review #14, #18 and #19 for prospective reuse; resolve #14 feedback and verify feed decoding and typed mapping.

## 2. PHASE_2 — semantics and policy

- [ ] 2.1 Test then implement D7 resolution against #21, including explicit invalid seeds and absent-policy handling.
- [ ] 2.2 Test then implement normalization and missingness against #12 and #15.
- [ ] 2.3 Address #17 review findings; test then implement veto, provenance and selection against #17 and #16.

## 3. PHASE_3 — deterministic bytes

- [ ] 3.1 Recheck #8 and #9 independently; test then implement typed rendering against #11 and permutation goldens.
- [ ] 3.2 Test malformed buffers before integrating independent lint from the reviewed #13 scope.

## 4. PHASE_4 — integration and verification

- [ ] 4.1 Test then connect native CLI, pipeline and atomic publication against #22; trace writes on rejection.
- [ ] 4.2 Replay every frozen case with and without output path; inject internal faults including 7 and 10; verify runtime isolation.
- [ ] 4.3 Report mismatches, unknowns, skipped cases, open review findings and quality gates by revision. Stop before promotion.
