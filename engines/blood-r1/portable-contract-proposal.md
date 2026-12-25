# Portable R1 contract — proposed experimental OpenSpec delta

**Status:** owner-selected design for experimental Blood PR #25 only. This is not an applied OpenSpec change, a migration promotion, or clinical-use approval. The production Python implementation, decision archive, existing required CI, and PR #23 remain unchanged. A later authoritative change would require its own recorded approval.

## Why / change surface

The same native ELF matched 85/94 synthetic historical cases on both observed interpreters (3.11.16 and 3.12.14); exact checks, 18 Blood tests, build, lint and 14 publication fault cases passed. Differences were confined to host recursion behavior, diagnostic presentation, and the applicability of the historical D7 no-seed decision. Portability must not depend on choosing whichever Python version happens to accept a result.

R1's approved feed schema permits a root fact object, a nested provenance object and scalar values. A valid seed permits a root object and nested `terms` list of nonempty strings. Both have at most two open JSON containers. A maximum of **16 simultaneously open containers** is eight times the current valid structure, bounds parser nesting well before the observed host-specific recursion failures, and retains ample room to diagnose malformed records. It adds no new clinical fields, values or certainty semantics.

## Proposed requirements

### Requirement: portable, bounded JSON decoding

Count one level for each parsed object or array, with a container root at level one, and decrement when its closing delimiter is consumed. Scalars and braces/brackets inside a correctly parsed JSON string do not add levels; escaped quotes and escape sequences are handled by the normal string decoder. Stop before entering the seventeenth container, including in a truncated record. Syntax faults encountered before that limit retain ordinary syntax diagnostics. Do not parse a rejected subtree just to choose a message or continue an unsafe recursion. Do not echo the rejected data or seed contents.

- Feed: a record reaching the seventeenth level receives exactly the line-level diagnostic `INPUT_CONTRACT_ERROR: line N exceeds JSON nesting limit (16 levels)`, exit family 3. Other records still undergo the existing per-record validation and accumulation order. If no fact survives, the existing selection diagnostic is also emitted; no document is published if any diagnostic exists.
- Seed: the limit gives `UNRESOLVED_POLICY: policy seed <canonical path repr> exceeds JSON nesting limit (16 levels)`, exit 2. The seed is not resolved, no compile is attempted, and no fallback is permitted.
- Exactly sixteen levels are permitted **by this resource bound alone**. The frozen contract still independently rejects invalid root shapes, invalid provenance, or inadmissible raw types.

#### Scenarios

- GIVEN a valid two-level feed and explicitly supplied two-level nonempty seed, WHEN compiled, THEN the existing document bytes are unchanged.
- GIVEN exactly 16 levels of arrays, objects or mixed containers, THEN apply ordinary syntax/contract/policy validation; GIVEN 17, THEN the portable resource-bound diagnostic above replaces any host recursion artifact.
- GIVEN malformed/truncated data before the resource bound, THEN retain its normal JSON rejection; GIVEN 17 levels already reached, THEN reject by the bound even if the suffix is missing.
- GIVEN braces/brackets in escaped JSON string content, THEN they never count as container opens.
- GIVEN a bad over-depth record between valid records, THEN report its physical line and enumerate other independent faults in established order, with no partial document or output mutation.

### Requirement: explicit policy seed for the Blood experiment

A supplied owner-approved, structurally valid, nonempty seed remains the only route to a resolved policy in this experiment. Missing `--policy-seed` returns exactly `UNRESOLVED_POLICY: explicit --policy-seed PATH with non-empty terms is required` and exit 2. Missing, unreadable, malformed, wrongly shaped, zero-term, empty-term, duplicate-key or otherwise rejected supplied seeds never silently become an empty set.

The recorded Python R1 deferral `APPROVAL-PHASE1.md — POLICY_SEED_DECISION = DEFERRED_BY_OWNER` is historical and remains unchanged. It is not carried over as authority for the Blood implementation. No clinical policy terms are invented. Synthetic seed terms in tests are only inert fixtures.

### Requirement: portable diagnostic text and identity, not content rewriting

Use the fixed Unicode 14 printable table already used by the R1 Python 3.11 reference and Blood pilot for *diagnostic repr only*. Choose double quotes only when the text contains a single quote and no double quote; otherwise single quotes. Escape selected quote/backslash, TAB, LF and CR; use lowercase `\xNN`, `\uNNNN`, or `\UNNNNNNNN` for nonprinting codepoints and isolated surrogates. The U+31350 unknown-key example must use `'\U00031350'`. This table is an explicit data version rather than the host's `isprintable`. No normalization, replacement, repr, or escaping of accepted clinical document glyphs is authorized here. Deterministic source identity and source-declared certainty remain unchanged.

For the unsupported mode fixture define the stable CLI message: `clinical-compiler: error: argument --mode: invalid choice: 'unsupported' (choose from NURSING_RECORD_TELEGRAPHIC)` (unquoted frozen mode token). It maps to exit 2; use canonical argument repr, not host argparse wording. Other established diagnostics in the common corpus are unchanged.

### Requirement: exact output and evidence

On nonzero exit, emit no stdout document, leave an existing destination byte-identical or an absent destination absent, and leave no residual temporary artifacts. The independent publication trace also checks no filesystem mutation attempts on rejected input and correct pre/post-rename outcomes for injected faults. Existing compiler-assigned certainty, provenance, conflict blocking, semantic normalization, linter, and document formats remain unchanged.

## Acceptance and historical comparison

Retain the original 94-case historical harness unchanged and both pinned Python source trees. The portable gate executes those same cases and preserves old-versus-hardened reference comparisons (17 previously observed hardening differences). Of the prior 85 cases matching both interpreter versions, two (feed/seed depth 988) are explicitly changed by the approved resource bound. Therefore require **83/83 unadjudicated historical cases to remain exact** against the hardened Python reference on each interpreter, and **11/11 named adjudicated cases** to match independent literal portable goldens (eight depth cases, Unicode repr, invalid mode, and no-seed). Do not filter failures or generate the expected portable bytes from Blood or from CPython output.

Add literal boundary, malformed/truncated, sibling, explicit-seed and quoted-string fixtures. For every fixture verify exact exit status, stdout, stderr, prior/absent destination, no residual files and deterministic ordering on both interpreters. Historical comparisons on the 11 adjudicated cases remain reported, even when they intentionally differ. Exact observed Python patch versions are pinned in experimental CI for reproducibility, not as the definition of Blood semantics. All protected production files and prior gates remain intact.

## Roadmap / scope constraint

1. Freeze this proposal and independent literal portable goldens; exercise them against the pre-change native executable (RED).
2. Implement the bound and explicit seed-only resolution in the candidate, without changes to clinical fields or production Python.
3. Rebuild, run native check/test/lint/build, both parity matrices and the independent native publication fault gate; require exact portable results and intact common historical cases (GREEN).
4. Independent review and separate authority before any official specification/application or Python oracle change, publication to main, deployment, or clinical use.
