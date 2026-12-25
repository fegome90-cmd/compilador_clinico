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
    C->>A: Resolve D7 and read JSONL
    A-->>C: Policy and facts or failure
    opt Valid invocation and input
        C->>P: Validate, normalize, admit, select and render
        P-->>C: Buffered bytes or diagnostics
        opt Clean render
            C->>L: Check complete bytes
            L-->>C: Verdict
        end
    end
    alt Success only
        C->>O: stdout or atomic file replacement
    else Rejection
        C-->>C: stderr and nonzero exit only
    end
```

Keep policy and input errors distinct. Preserve the reference's first
applicable family in stage order: contract 3, type 4, ambiguity 5, policy 6,
provenance 7, selection 8, render 9, lint 10. Usage, unreadable input or
invalid seed yield 2 before compilation; unexpected failures yield 70.
Only 0 publishes. Stage file output beside its destination after successful
lint, clean up on failure and never truncate the old file in advance.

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

PHASE_0 compares documented baseline claims against the pinned tree and
existing environment. Count contradicted claims plus UNKNOWN claims;
enumerate separately. Require zero and no unresolved scope conflicts.
Use only permitted read-only checks; no installs, environment changes,
network, service operations or external writes in execution phases.
If evidence needs a prohibited operation, report UNKNOWN, never bypass it.

At the PHASE_0 exit present an unfilled decision envelope: continuation is
blocked pending owner selection of one input (STRUCTURED_FEED_ONLY to
continue; free text requires a new proposal), one seed disposition (APPROVED
with owner seed or DEFERRED_BY_OWNER with durable citation), and whether to
authorize PHASE_1 or stop. State effects and next action for each; missing
or invalid selections stop. No executor decisions. Each subsequent phase
needs an updated phase-specific record. No phase grants merge or deployment.
