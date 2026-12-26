# Design: one isolated candidate, one external oracle

## R1 applicability for owner review

Apply the seven current R1 domains to Blood prospectively. Preserve their
observable clinical rules, phase gates, evidence and safety constraints.
Python-specific mechanisms (tuple, argparse, project scripts, package paths,
pytest coverage, mypy and ruff) remain binding for Python; propose immutable
Blood stage values and an independent binary, not Python registration or a
waiver of Python checks. Do not reuse historical R1 commits as today's
baseline, historical permissions as grants, or a Python coverage result as
Blood coverage. If the owner does not accept this mapping, stop and revise
the bundle. No change to current normative files.

Final acceptance requires zero failed Python tests, measured branch coverage
at least 95%, successful strict mypy and ruff, and a green repository gate.
Require an independently measured Blood branch result of at least 95% for
the candidate, zero failed or skipped required cases, zero mismatched
observations, zero unresolved review findings and zero unknowns. If native
measurement is unavailable, block rather than substituting Python metrics.

Two inherited obligations are distinct from those measurements:

- At the final gate enumerate every file recursively under the Python
  src/clinical_compiler/{passes,linter,renderers,adapters} trees. Record the
  revision, paths, byte sizes, raw zero-byte count and any applicable recorded
  design decision per exception. Require zero empty files or documented
  coverage of every exception; unknown inventory or any unexplained empty
  file blocks. Blood files cannot substitute for this check. No deletion,
  exception or measurement is authorized by this proposal.
- Permute equivalent validated sets before normalization, not just survivors
  of admissibility. Compare canonical facts, provenance, source references,
  conflict messages and ordered diagnostics at corresponding stages and
  final bytes or absence. Include equal-authority conflicts and retain
  their pre-admissibility evidence even when no fact survives. Cross-run
  golden checks cannot substitute for these comparisons.

## Candidate interface and isolation

Proposed invocation: `clinical-compiler-blood compile INPUT [--mode NURSING_RECORD_TELEGRAPHIC] [--policy-seed PATH] [--output PATH]`.
Use only the pre-provisioned toolchain and standard library. No Python
process, embedded interpreter, Python-generated intermediate input or
fallback. A separate test driver may run the pinned Python CLI on identical
synthetic bytes; it never supplies candidate values. No production routing.

```mermaid
sequenceDiagram
    participant C as Blood CLI
    participant A as Policy and feed adapters
    participant P as Typed pipeline
    participant L as Independent linter
    participant O as Output
    C->>A: After argument validation read INPUT bytes
    opt Read succeeded
        C->>A: Resolve D7
        opt Resolved policy
            C->>A: Decode JSONL
        end
    end
    A-->>C: Policy, records and handled diagnostics or fatal failure
    opt Resolved policy and no fatal failure
        C->>P: Validate, normalize and admit survivors
        P->>P: Select even from an empty set
        P-->>C: Selection and accumulated diagnostics
        opt Selected document and no diagnostics
            C->>P: Render and check entry roles
            P-->>C: Buffered bytes or diagnostics
            opt Clean render
                C->>L: Check complete bytes
                L-->>C: Verdict
            end
        end
    end
    alt Clean lint with no diagnostics
        C->>O: stdout or atomic file replacement
        O-->>C: Completion or publication error
    else Rejection
        C-->>C: stderr and nonzero exit only
    end
```

Keep policy and input errors distinct. Preserve the reference's first
applicable family in stage order: contract 3, type 4, ambiguity 5, policy 6,
provenance 7, selection 8, render 9, lint 10. Usage, unreadable input or
handled seed faults yield 2 before compilation; unexpected failures yield 70.
Priority selects only the exit code. Quarantine blocked facts, continue
processing survivors and enumerate every diagnostic in reference order as
`CODE: message` with ` (path)` when present. Preserve LF and literal prefixes
`clinical-compiler: error:`, `UNRESOLVED_POLICY:` and
`clinical-compiler: internal error:` including exception type and detail.
Unreadable INPUT wins over a faulty seed; a faulty seed wins over malformed
but readable clinical bytes. JSONDecodeError and an escaping RecursionError
are distinct: the latter reaches 70 for either parser, not a usage error.
Measure each oracle's boundary rather than prescribing a nesting limit.

Before publication, rejection means no document write attempt. After clean
lint, success returns 0 only after delivery. For file output, create a
sibling temporary file, write, flush, fsync, replace, then fsync the parent.
Before replacement, I/O failure can involve temporary writes; clean up and
preserve the prior destination. After replacement, directory sync failure
can leave the complete new file visible with durability unknown. Both are
internal errors (70), not clinical rejections. A stream write may likewise
fail after partial delivery. Do not promise rollback or retry blindly.
Use cli.py as publication evidence; the generalization in docs/agent/RUNTIME.md
does not distinguish these failures. Flag this discrepancy for review.

## Frozen fault corpus and evidence

Incorporate by reference the structured rows and conditions of
openspec/changes/archive/2026-08-29-clinical-compiler-r1/design.md:87–108
at the proposal baseline (whole-file SHA-256
`75335698149cee43243c2db6ef45d6d716c07de6dd60903fc19ac5ed45c7d9ef`).
This freezes content, not permissions or proof of independent authorship.
Before activation require documentary verification that corpus authorship
is independent of the implementer; absent proof blocks, never self-certify
or substitute implementer-generated cases.

| IDs | Required observation |
| --- | --- |
| PC-1, PC-2 | Clean unassessed FC; clean assessed TA absence with lineage, respectively |
| FC-01 through FC-04 | INPUT_CONTRACT_ERROR; FC-04 only rejects non-structured input, no text parser |
| FC-05 | TYPE_ERROR |
| FC-06 | SEMANTIC_AMBIGUITY_BLOCK |
| FC-07 | POLICY_VIOLATION even with injected CONFIRMED, using authorized test material only |
| FC-08 | PROVENANCE_ERROR |
| FC-09 | DOCUMENT_SELECTION_ERROR |
| FC-10 | RENDER_ERROR |
| FC-11 | LINT_FAILURE |
| FC-12 | Clean, no policy violation under documented deferral only |

Exercise unreachable faults at internal seams (7, 9, 10), not as invented CLI
inputs. Record both the archived FC-09 selection premise and the empty-feed
CLI witness separately. FC-09 may accompany earlier faults: expect the
selection diagnostic as well, not necessarily exit 8. FC-11 requires
both role validation in the renderer before serialization loses that field
and independent lint of deliberately corrupted bytes in a separate case.
Require a producing stage and failing regression
test under mutation for each of eight codes, zero silently accepted unsafe
facts and at least one failing test per membership or veto mutation.
No skipped required branch: unresolved applicability goes to the owner.

The supplemental differential matrix is not this corpus. Use the pinned
Python tree on Linux x86_64 with CPython 3.11 for CI-reference cases and
3.12 for U+31350; run both versions for nesting and record discrepancies
separately. Pin exact patch, platform, locale, recursion settings, argv,
paths, input and seed digests per case before comparison. Missing tools,
unreproducible bytes or incompatible oracle expectations block acceptance;
do not install tools, silently normalize errors or choose a convenient oracle.

## Applicability requiring explicit disposition

Before PHASE_0, require a traceable disposition for each mapping below
in the independent review and applicable owner record. Identify the R1
requirement, evidence and remaining gap separately. These are proposed
scope boundaries, not findings of equivalence. Silence, signature alone
or successful CI cannot cure a literal conflict. If any mapping would
require a normative change, stop for a separate change, not an exception
implied by this bundle.

1. **Read-Only Phase 0 / Baseline Verification Gate.** Historical c6578b6
   and openspec/changes/clinical-compiler-r1/outputs/inventory/ describe
   the R1 run only. The proposed revision and isolated evidence path below
   identify a new comparison, not a rerun or amendment of that inventory.
   Require explicit applicability of both substitutions; never write into
   the archive or count previous results toward the twelve claims.
2. **Zero-Dependency CLI.** Preserve the Python [project.scripts] binding
   clinical-compiler = clinical_compiler.cli:main and zero runtime
   dependencies. The additional binary is a separately invoked test
   candidate, neither a replacement nor evidence of Python registration.
   Require confirmation that registration applies to the installed Python
   CLI, not an obligation to package this candidate as a Python entry point.
3. **Documentation.** Check README.md and docs/architecture.md separately
   for nonempty content covering pipeline, contracts and invariants. The
   latter is a compatibility pointer, not that narrative. Trace each topic
   to docs/agent/ARCHITECTURE.md as the current authority under AGENTS.md;
   record literal coverage and linked coverage separately. If linked
   coverage is not sufficient under R1, require separate remediation.
   Retain both ignore-file checks below.
4. **Policy Content Governance.** The following interpretation concerns
   where terms reside, not who can supply them or which option is selected.

R1 describes populated NEVER_AUTO_TERMS; AGENTS.md and adapters/seed.py
instead keep the core empty and use PolicyResolution.terms. Propose exact
effective membership, never mutate core. Require explicit reconciliation
of this conditional mapping before activation, not a seed choice.
In the populated branch compare effective terms to the exact owner seed
in both directions (no missing or extra members); separately verify the
immutable empty core. This does not demonstrate literal population of
NEVER_AUTO_TERMS. In the deferred branch verify the decision citation and
empty effective set; local FC-07 injection never populates runtime policy.
Python cites a historical deferral when the flag is
absent. Blood may mirror this only with a durable applicable owner deferral.
With an approved seed and no applicable deferral, require the explicit seed;
omission is unresolved, not permission for an empty policy. That branch
diverges from Python: block parity and seek separate adjudication before
implementation, not a silent change to either contract. Never fall back
from a faulty explicit seed. Only at PHASE_0 exit, after the owner's seed
decision, document FC-12 applicability against that decision. With applicable
deferral require the clean control; otherwise require explicit disposition
of its unmet precondition and the omitted-flag discrepancy before PHASE_1.
Never simulate deferral, silently skip the control or mark it passed.

## Evidence and decisions

Bind proposal.md, design.md, tasks.md, then specs/<domain>/spec.md in ASCII
domain order. Hash each file's raw bytes with SHA-256; hash the concatenated
ten lowercase hexadecimal digests (640 ASCII bytes, no names, separators or
newline) with SHA-256. Keep receipts, decisions, progress and individual
hash lists outside these ten files. Do not tick frozen tasks in place.

Before any phase, reconcile both stores by digest, obtain a contract audit
and post-repair consistency check on the final hashes, and require Felipe
Gonzalez to author a separate dated durable decision naming the change,
manifest, R1 mapping, exact phase and receipt reference. Require independent
reviewer identity and verification of that record. Missing evidence, drift
or any UNKNOWN blocks activation; after edits repeat hashing, mirroring,
audit, consistency check and authorization. Request PHASE_0 only first.

PHASE_0 mapping proposed for explicit authorization only: compare the
proposal's pinned main tree instead of historical c6578b6; isolate proposal
metadata from that comparison. Use only
openspec/changes/migrate-clinical-flow-to-blood/outputs/inventory/ for
evidence, never the historical R1 path. No source or environment mutation.
The counted baseline claims are exactly the following (one per number):

1. The reference tree matches the pinned main revision.
2. The formatter consumes test columns rather than raw clinical JSONL.
3. The structured contract includes numeric FC and textual TA.
4. The Python suite has zero failures.
5. Python measured branch coverage is at least 95%.
6. Strict mypy exits zero.
7. Ruff exits zero.
8. The old policy tautology has a membership-sensitive replacement.
9. TYPE_ERROR has a producer.
10. PROVENANCE_ERROR has a producer.
11. .coverage is ignored.
12. .mimosa/ is ignored.

Classify each once from evidence, not archived results. BASELINE_ANOMALIES
= number contradicted plus number UNKNOWN; list separately. Zero passes
this count only. Any positive count blocks for owner adjudication; snapshot
drift outside allowed writes or unresolved scope also blocks.
Use only permitted read-only checks in PHASE_0. No installs, environment
changes, network, process or service management, or external writes in
execution phases. If fresh-process evidence cannot be obtained through
permitted verification, block rather than infer permission to launch it.
If evidence needs a prohibited operation, report UNKNOWN, never bypass it.

At PHASE_0 exit present separate evidence-based input, seed-format and
hygiene dossiers. Compare structured feed and free-text telegraphic notes
symmetrically with costs, risks and evidence for each, no recommendation,
ranking, default or preselection. Describe seed structure only, no terms.
Include the complete input envelope in both the input dossier and
decision-gate.md. For every envelope include reason_for_block, question,
options, option_effects, selection_mode, allowed_answer_domain and
continuation_after_each_answer. Leave all decision fields blank.

Only the owner may state INPUT_CONTRACT_DECISION (one input), seed status
(APPROVED with seed or DEFERRED_BY_OWNER with citation) and continuation
(authorize PHASE_1 or stop) in a separate record. Check scope after the
decision: free text needs another proposal, not expansion of this one.
Missing, incompatible or executor-made choices block. Each later phase
needs an updated phase-specific record. No phase grants merge or deployment.
