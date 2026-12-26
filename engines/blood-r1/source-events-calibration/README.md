# Fixed native fixture calibration (experimental, not a coverage gate)

This isolated experiment follows the two stopped attempts in #29. It adds a single
throwaway `compiler/rewrite/*_tests.blood` test to the staged, pinned public Blood
compiler checkout, using the compiler member's existing test-only batch. There is
no new executable helper, service capability, dependency, compiler manifest
change, production entrypoint, or generic source inventory exporter.

The test accepts only the full original synthetic fixture literal and computes
the inventory and transformed source from its actual Surface AST; it compares
all bytes against independent original-offset and rewritten source literals.
Distinct AST IDs are checked within the test but never exported or invented.
The host independently checks the fixture pins, decoded literals, source ranges,
and expected byte replay. Native test execution is separately required; a
synthetic receipt shape is not execution evidence.

The same authorized fresh runner executes one exact `--engine native` test and
checks the actual exit and receipt (one executed default case, uncached, Complete,
no budget/cutover/refusals). Only then may the host copy the exact predeclared
transformed literal as the output proven by that fixed test. A separately built
synthetic fixture with unchanged ordered C sink compares all eleven original
and instrumented behaviors, exact event traces and eight literal unions.
The impossible `E_B:true` remains in the fifteen fixture outcomes.

Pins: Blood v0.0.23, upstream `f3fc22cb0beab5bef698feaf274a7d472deb61af`,
archive SHA256 `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`.
The selected compile/test target is
`compiler/rewrite/source_events_calibration_tests.blood`; the workflow only
runs on opening this exact repository/branch experiment as a pull request.
All hashes are checked before Python imports or native execution. No raw
clinical data, exported AST, binary release or new authority. Source semantic
coverage for R1 remains BLOCKED; this is not evidence of 95% coverage. Stop at
the first concrete failure without retry, repin, widening capabilities or
promoting this experiment into the official compiler.

The prior exact ordered counter, fixture, known answers and validator code are
reused unchanged. The V2 host validator rejects contradictory native receipt
states, including a failed or budget-limited observation with a passing summary.
