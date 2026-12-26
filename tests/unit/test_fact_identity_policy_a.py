"""Proposed policy A: compilation-local identity, synthetic fixtures only.

This candidate requires an owner decision before it can become normative R1.
"""

import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import clinical_compiler
from clinical_compiler.adapters.seed import (
    DEFERRED_BY_OWNER_DECISION,
    PolicySeedFault,
    approved_empty_by_deferral,
    populated_policy,
    unresolved_policy,
)
from clinical_compiler.adapters.structured_feed import parse_feed
from clinical_compiler.core.diagnostics import DiagnosticCode
from clinical_compiler.core.types import Certainty
from clinical_compiler.passes.input_validation import run_input_validation
from clinical_compiler.pipeline import CompileRequest, derive_exit_code, run

MODE = "NURSING_RECORD_TELEGRAPHIC"
DUPLICATE_MESSAGE = "fact_id is duplicated within the compilation"
POLICY = populated_policy(frozenset({"synthetic-veto"}))


def _row(
    fact_id: str,
    field: str,
    value: object,
    source: str,
    kind: str = "monitor",
    certainty: str | None = None,
    *,
    sort_keys: bool = False,
) -> bytes:
    record: dict[str, object] = {
        "fact_id": fact_id,
        "field_id": field,
        "raw_value": value,
        "provenance": {"source_kind": kind, "source_ref": source},
    }
    if certainty is not None:
        record["source_asserted_certainty"] = certainty
    return (json.dumps(record, sort_keys=sort_keys) + "\n").encode()


FC = _row("synthetic-fc", "FC", 70, "synthetic-a", certainty="confirmed")
TA = _row("synthetic-ta", "TA", "118/77", "synthetic-b")
UNIQUE = FC + TA


def _assert_collision(*rows: bytes, occurrences: int = 2) -> None:
    data = b"".join(rows)
    result = run(CompileRequest(data, MODE, POLICY))
    assert derive_exit_code(result.diagnostics) == 3
    assert result.document is None
    duplicates = [
        issue for issue in result.diagnostics
        if issue.message == DUPLICATE_MESSAGE
    ]
    assert len(duplicates) == occurrences
    assert all(
        issue.code is DiagnosticCode.INPUT_CONTRACT_ERROR
        for issue in duplicates
    )
    parsed = parse_feed(data)
    facts = tuple(
        entry.fact.fact for entry in parsed.records if entry.fact is not None
    )
    validation = run_input_validation(facts)
    assert len(validation.admitted) + len(validation.diagnostics) == len(facts)
    assert all(fact.fact_id != "synthetic-fc" for fact in validation.admitted)
    assert all(
        fact_id != "synthetic-fc"
        for fact_id, _ in result.source_asserted_certainties
    )


def test_exact_replay_rejected_under_a() -> None:
    _assert_collision(FC, FC, TA)


def test_same_identity_other_field_rejected_in_all_orders() -> None:
    changed = _row("synthetic-fc", "TA", "118/77", "synthetic-a")
    for order in itertools.permutations((FC, changed, TA)):
        _assert_collision(*order)


def test_same_identity_other_value_and_source_rejected() -> None:
    for changed in (
        _row("synthetic-fc", "FC", 91, "synthetic-a"),
        _row("synthetic-fc", "FC", 70, "synthetic-c", "lab"),
        _row("synthetic-fc", "FC", 70, "synthetic-a", certainty="candidate"),
        _row("synthetic-fc", "FC", None, "synthetic-a"),
        _row("synthetic-fc", "FC", 70.0, "synthetic-a", certainty="confirmed"),
    ):
        _assert_collision(FC, changed, TA)
        _assert_collision(changed, FC, TA)


def test_different_json_bytes_do_not_create_a_new_identity() -> None:
    reordered = _row(
        "synthetic-fc", "FC", 70, "synthetic-a",
        certainty="confirmed", sort_keys=True,
    )
    escaped = FC.replace(b"synthetic-fc", b"synthetic-\\u0066c")
    assert FC != reordered and FC != escaped
    _assert_collision(FC, reordered, TA)
    _assert_collision(FC, escaped, TA)


def test_three_occurrences_quarantine_every_repeated_identity() -> None:
    _assert_collision(FC, FC, FC, TA, occurrences=3)


def test_two_duplicate_groups_quarantine_without_a_winner() -> None:
    result = run(CompileRequest(FC + TA + FC + TA, MODE, POLICY))
    assert result.document is None
    assert derive_exit_code(result.diagnostics) == 3
    assert sum(d.message == DUPLICATE_MESSAGE for d in result.diagnostics) == 4
    assert result.source_asserted_certainties == ()


def test_unique_ids_keep_distinct_evidence_and_previous_conflict_semantics() -> None:
    second = _row("synthetic-second", "FC", 70.0, "synthetic-c", "lab", "candidate")
    expected = run(CompileRequest(FC + second + TA, MODE, POLICY))
    assert expected.document is not None
    assert expected.diagnostics == ()
    assert expected.source_asserted_certainties == (
        ("synthetic-fc", Certainty.CONFIRMED),
        ("synthetic-second", Certainty.CANDIDATE),
    )
    for order in itertools.permutations((FC, second, TA)):
        assert run(CompileRequest(b"".join(order), MODE, POLICY)) == expected
    conflict = _row("synthetic-second", "FC", 91, "synthetic-c", "lab")
    result = run(CompileRequest(FC + conflict + TA, MODE, POLICY))
    assert derive_exit_code(result.diagnostics) == 5
    assert result.document is None


def test_exact_identity_is_run_local_and_not_normalized() -> None:
    for data in (UNIQUE, UNIQUE, TA + FC):
        result = run(CompileRequest(data, MODE, POLICY))
        assert derive_exit_code(result.diagnostics) == 0
        assert result.document is not None
    second = _row("synthetic-FC", "FC", 70, "synthetic-a")
    third = _row("synthetic-fc ", "FC", 70, "synthetic-a")
    assert run(CompileRequest(FC + second + third + TA, MODE, POLICY)).document


def test_raw_invalid_record_preserves_existing_fault_precedence() -> None:
    # Invalid rows never become SourceFactIR; an identity collision
    # among valid candidate facts is not an excuse to reinterpret them.
    invalid = _row("synthetic-fc", "FC", "70", "synthetic-a")
    result = run(CompileRequest(FC + invalid + TA, MODE, POLICY))
    assert result.document is None
    assert derive_exit_code(result.diagnostics) == 4
    assert all(d.message != DUPLICATE_MESSAGE for d in result.diagnostics)


def test_policy_authority_and_veto_are_unchanged() -> None:
    resolved_empty = approved_empty_by_deferral(DEFERRED_BY_OWNER_DECISION)
    assert run(CompileRequest(UNIQUE, MODE, resolved_empty)).document
    assert run(CompileRequest(FC + FC + TA, MODE, resolved_empty)).document is None
    unresolved = unresolved_policy(PolicySeedFault.EMPTY_TERMS, "synthetic")
    blocked = run(CompileRequest(UNIQUE, MODE, unresolved))
    assert blocked.document is None
    assert blocked.policy == unresolved
    veto = _row("synthetic-veto-id", "TA", "synthetic-veto", "synthetic-a")
    denied = run(CompileRequest(FC + veto, MODE, POLICY))
    assert derive_exit_code(denied.diagnostics) == 6
    assert denied.document is None


def _cli(*args: str) -> subprocess.CompletedProcess[bytes]:
    module_file = clinical_compiler.__file__
    assert module_file is not None
    # Use this exact source checkout, not an unrelated installed CLI.
    env = {**os.environ, "PYTHONPATH": str(Path(module_file).resolve().parent.parent)}
    return subprocess.run(
        [
            sys.executable, "-B", "-c",
            "from clinical_compiler.cli import main; raise SystemExit(main())",
            "compile", *args,
        ],
        env=env,
        capture_output=True,
        check=False,
    )


def test_cli_collision_emits_no_stdout_or_output_and_preserves_old_bytes() -> None:
    with tempfile.TemporaryDirectory(prefix="synthetic-identity-a-") as tmp:
        root = Path(tmp)
        fixture = root / "input.jsonl"
        seed = root / "seed.json"
        destination = root / "document.txt"
        fixture.write_bytes(FC + FC + TA)
        seed.write_text('{"terms":["synthetic-veto"]}', encoding="utf-8")
        args = (str(fixture), "--policy-seed", str(seed))
        stdout = _cli(*args)
        assert stdout.returncode == 3 and stdout.stdout == b""
        assert stdout.stderr.count(DUPLICATE_MESSAGE.encode()) == 2
        missing = _cli(*args, "--output", str(destination))
        assert missing.returncode == 3 and missing.stdout == b""
        assert not destination.exists()
        sentinel = b"previous synthetic output\n"
        destination.write_bytes(sentinel)
        before = destination.stat()
        rejected = _cli(*args, "--output", str(destination))
        assert rejected.returncode == 3 and rejected.stdout == b""
        assert destination.read_bytes() == sentinel
        after = destination.stat()
        assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)
        assert set(root.iterdir()) == {fixture, seed, destination}
        fixture.write_bytes(UNIQUE)
        clean = _cli(*args)
        assert clean.returncode == 0 and clean.stderr == b""
        assert clean.stdout == run(CompileRequest(UNIQUE, MODE, POLICY)).document
        written = _cli(*args, "--output", str(destination))
        assert written.returncode == 0 and written.stdout == b""
        assert destination.read_bytes() == clean.stdout
        seed.write_text('{"terms":[]}', encoding="utf-8")
        blocked_seed = _cli(*args, "--output", str(destination))
        assert blocked_seed.returncode == 2 and blocked_seed.stdout == b""
        assert destination.read_bytes() == clean.stdout
        assert set(root.iterdir()) == {fixture, seed, destination}
