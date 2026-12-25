# Independent Blood candidate for the R1 clinical flow

## Why

One flow remains unverified: structured JSONL to a complete telegraphic
document or a fail-closed rejection, without Python at runtime. At main
d46de752c3227d4aaa6c6a09c53c9d614f8822a2 the Blood formatter accepts test
columns, not raw clinical input. Partial local wiring and CLI observations
are not evidence of equivalence.

## What Changes

Propose a separate Blood CLI under blood/ and differential checks under
parity/ and blood/ only, in separately authorized phases. Keep Python
(src/clinical_compiler, including cli, pipeline, adapters, passes, core,
renderers and linter) unchanged as the reference. No production switch,
free text, OKF data, new clinical rules, seed content, runtime dependencies,
protected-path edits, packaging changes or CI/control changes.

## Capabilities

### Modified Capabilities

Add candidate-specific obligations to clinical-fact-model, input-contract,
pipeline-passes, diagnostics-policy, determinism-rendering, cli-surface
and phase0-verification. These proposed deltas do not replace current specs.

## Impact and rollback

A divergent diagnostic or partial write could conceal a clinical rejection.
Zero write attempts applies to rejection before publication, not an I/O
failure during delivery. A replaced file may survive a directory sync error.
Keep the candidate disconnected. Stop on any unexplained difference; discard
unpublished output, quarantine the affected candidate and keep the existing
Python entry point. Withdraw the proposal or seek a separately reviewed
revert of specific pilot changes, never rewrite history or the R1 archive.

## Prospective regularization

- #7–#9: inventory the merged reference, formatter and ordering as historical
  evidence only. Record original revisions and authorization gaps; require
  fresh review and replay before future reuse, otherwise exclude them.
- #11–#19, #21 and #22: keep all eleven pilots paused. Inventory exact heads,
  dependencies and review threads after activation. No rebase, fix, test,
  integration or merge is authorized here. After the applicable future
  authorization, re-propose in-scope deltas against the reviewed baseline
  with new evidence per revision; isolate or retire anything outside scope.
- Neither prior work nor a green check, review or merge constitutes phase
  approval. Never backdate decisions. An unresolved discrepancy blocks reuse.

## Activation boundary

Draft only. Follow openspec/config.yaml and the current phase0-verification
gate, not archived permissions. Require matching OpenSpec and shared Engram
copies, a validation receipt and a separate durable owner record verified by
a reviewer other than the executor. This proposal is none of those records.
The design lists unresolved corpus independence, baseline and inventory
mapping, documentation, interface and D7 applicability. Resolve those
dependencies before activation. For D7 this means only the conditional
mapping, not a seed choice. Input, seed or deferral, FC-12 applicability
and continuation belong at PHASE_0 exit. Unresolved divergence blocks PHASE_1.
No execution, including PHASE_0, follows from publication.
