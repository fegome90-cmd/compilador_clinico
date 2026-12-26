#!/usr/bin/env python3
"""Synthetic closure regressions of historical Blood pilots; no release authority.

Reuses the existing differential driver and historical test generators.
Run the native linter module on a separately reviewed source-only scratch copy;
run the CLI cases against the exact unchanged candidate ELF. No release gate here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from itertools import product
from pathlib import Path

import differential_current as history

MAIN_COMMIT = "be29ea42e2496cb5908e6024d07fbe9f43998065"
MAIN_TREE = "d9c03c356053850bfb7fdb27360c1b7bb4ec4a79"
DRIVER_BLOB = "e488a3a8c78f183d5fa3549f22a570757dbd5b4b"
STRICT_A_FILE = "src/clinical_compiler/passes/input_validation.py"
STRICT_A_BLOB = "cd60bec71e9bbc792d9bbaa8a5bf16dc610522c9"
ELF_SHA = "7083b698d7fd2a2f11dd3e1bf23ffbf46739fe79c33c6ee763129f9c93b75caa"
SURFACES = ("stdout", "existing", "absent")
DOC = b"FC: 72 [present] [monitor synthetic-origin]\nTA: unknown [not_assessed]\n"
EMPTY_SEED = b'{"terms":[]}'
MODE_DIAGNOSTIC = (
    "clinical-compiler: error: argument --mode: invalid choice: "
    "'\\U00031350' (choose from NURSING_RECORD_TELEGRAPHIC)\n"
).encode()



def verify_current(reference: Path) -> None:
    """Current #34 Python source equals the old gate's oracle plus strict A."""
    assert history.git_blob(Path(history.__file__).read_bytes()) == DRIVER_BLOB
    expected = dict(history.ORACLES["experimental"]["blobs"])
    expected[STRICT_A_FILE] = STRICT_A_BLOB
    actual = {
        str(p.relative_to(reference)): p
        for p in (reference / "src").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    assert set(actual) == set(expected), "Current oracle path set differs"
    for name, file in actual.items():
        assert history.git_blob(file.read_bytes()) == expected[name], name


def linter_vectors(reference):
    """Transfer #13 conformance families to the current two-field contract.

    #13 historical test_conformance.py blob 99bc61ac71284b7753bf8eb46bdf1f9871d89cc6.
    The old golden files are not opened; known synthetic complete documents
    replace historical sample data. Use the actual current public linter as
    the oracle; a separate native test must execute these same raw bytes.
    """
    sys.path.insert(0, str(reference / "src"))
    from clinical_compiler.adapters.contract import ALLOWED_SOURCE_KINDS, CONTRACT
    from clinical_compiler.core.types import Missingness
    from clinical_compiler.linter.conformance import (
        LINTER_CANONICAL_BREAKING_CHARACTERS,
        lint_conformance,
    )

    mode = history.MODE
    nested = (
        b"FC: [missing] [present] [monitor a] b]\n"
        b"TA: unknown [not_assessed]\n"
    )
    rows = []
    by_input = {}

    def observe(name, data, document_mode=mode, literal=None, portable=None):
        result = lint_conformance(data, document_mode)
        messages = tuple(d.message for d in result.diagnostics)
        assert all(d.code.value == "LINT_FAILURE" for d in result.diagnostics)
        assert result.admitted == (() if messages else (data,)), name
        if literal is not None:
            assert messages == literal, (name, messages)
        expected = messages if portable is None else portable
        key = (data, document_mode)
        if key in by_input:
            prior = by_input[key]
            assert prior["native_expected_diagnostics"] == list(expected)
            prior["aliases"].append(name)
            prior["literal_asserted"] |= literal is not None
            return
        row = {
            "name": name, "aliases": [], "data_hex": data.hex(), "mode": document_mode,
            "python_diagnostics": list(messages),
            "native_expected_diagnostics": list(expected),
            "literal_asserted": literal is not None,
            "portable_divergence": portable is not None and messages != portable,
        }
        by_input[key] = row
        rows.append(row)

    for j, doc in enumerate((DOC, nested)):
        for i, data in enumerate((doc, doc[:-1], doc+b"\n", doc*2, doc.replace(b"\n", b"\r\n"))):
            observe(f"golden-mutation-{j}-{i}", data, literal=() if i == 0 else None)
    for i, data in enumerate((b"", b"\n", b"\r\xff", b"\xed\xa0\x80\n", b"\xc0\x80\n", b"\xf0\x90")):
        for j, document_mode in enumerate((mode, "otra'\n", "")):
            observe(f"bytes-mode-{i}-{j}", data, document_mode)

    # Literal precedence witnesses: mode before bytes, byte checks before syntax.
    observe("literal-mode-precedence", b"\r\xff", "",
            ("unknown document mode '' — no conformance rules are available to validate against",))
    observe("literal-byte-precedence", b"\r\xff", mode, (
        "document does not end with exactly one final newline",
        "document contains a carriage return — mode output is LF-only",
        "document bytes are not valid UTF-8",
    ))
    order_error = ("document must contain each contract field exactly once in codepoint order",)
    first, second = DOC.splitlines(keepends=True)
    observe("literal-complete-field", first, literal=order_error)
    observe("literal-field-order", second + first, literal=order_error)
    observe("portable-linter-invalid-mode-u31350", b"\r\xff", "\U00031350",
            portable=("unknown document mode '\\U00031350' — no conformance rules are available to validate against",))

    # Historical vocabulary cross-product plus companion line for R1 completeness.
    for i, (field, token, kind) in enumerate(product(
        CONTRACT, (*Missingness, "invalid"), (*sorted(ALLOWED_SOURCE_KINDS), "other", "")
    )):
        glyph = {"not_assessed": "unknown", "present": "a: [b] [present]"}.get(token, token)
        source = f" [{kind} n [a]]" if kind else ""
        line = f"{field}: {glyph} [{token}]{source}\n".encode()
        companion = f"{'TA' if field == 'FC' else 'FC'}: unknown [not_assessed]\n".encode()
        observe(f"vocabulary-{i:02}", line+companion if field=="FC" else companion+line)

    for i, line in enumerate((
        "FC:  [present] [lab ref]",
        "TA: unknown [not_assessed] [monitor x]",
        "FC: x [missing] [lab ]",
        "FC: x [present] [lab x [missing] [lab ]",
        "FC: x [present] [lab x [missing] [bad]]",
        "FC: x [present] [lab x [missing]]",
        "FC: x [present] [lab\u3000ref]",
        "FC: x [present] [lab x]\u00a0",
        "F\x1cC: x [unknown]",
        "FC: x [A]",
        "FC:  []",
        ": x [unknown]",
        "??: a'\\診\u200b\ue000\U000f0000 [missing] [nope \t\u2002]",
    )):
        observe(f"grammar-order-{i:02}", f"{line}\n\n{line}\n{line}\n".encode())

    for c in sorted(LINTER_CANONICAL_BREAKING_CHARACTERS):
        observe(f"breaker-known-{ord(c):04x}",
                f"FC: a{c} [present] [lab x]\nTA: 1 [present] [lab {c}]\n".encode())
        observe(f"breaker-invalid-{ord(c):04x}",
                f"X: a{c}\t [missing] [other ]\nX: b [invalid]\n".encode())
    assert len({row["name"] for row in rows}) == len(rows)
    assert any(not row["python_diagnostics"] for row in rows)
    assert any(row["python_diagnostics"] for row in rows)
    return rows


def emit_linter_module(rows) -> bytes:
    """Generate test-only Blood source, never mutate production candidate.

    Each case calls the *public* conformance function independently of rendering,
    using the fixed arrays form already present in the integrated native tests.
    String escapes in expected diagnostics are JSON-style; no executable
    fixture data, interpolation, or source input from outside this corpus.
    Syntax/build/runtime remain unverified until the authorized Blood gate.
    """
    chunks = ["namespace historical_linter_regressions\n\n"]
    def quoted(s):
        assert "$" not in s  # fixture strings contain no interpolation
        return json.dumps(s, ensure_ascii=False)
    for row in rows:
        data = bytes.fromhex(row["data_hex"])
        expected = row["native_expected_diagnostics"]
        chunks.append(f'test "historical #13 {row["name"]}" {{\n')
        if data:
            chunks.append(f"    let data: [u8; {len(data)}] = [{', '.join(map(str, data))}]\n")
            argument = "data"
        else:
            argument = '""'
        chunks.append(f"    let errors = conformance.lint_conformance({argument}, {quoted(row['mode'])})\n")
        chunks.append(f"    assert errors.len() == {len(expected)}\n")
        for j, message in enumerate(expected):
            chunks.append(f"    assert errors[{j}] == {quoted(message)}\n")
        chunks.append("}\n\n")
    return "".join(chunks).encode("utf-8")

def check_missing(backend, source, root, surface):
    """Use the same output observation contract for a nonexistent INPUT path."""
    seed, target = root / "seed.json", root / "record.txt"
    seed.write_bytes(EMPTY_SEED)
    target.unlink(missing_ok=True)
    args = [*backend, "compile", str(root / "missing-input.jsonl"),
            "--policy-seed", str(seed)]
    if surface == "existing":
        target.write_bytes(history.PRIOR)
    if surface != "stdout":
        args.extend(["--output", str(target)])
    before = set(p.name for p in root.iterdir())
    env = {"PATH": os.defpath, "HOME": str(root), "LANG": "C.UTF-8",
           "LC_ALL": "C.UTF-8", "PYTHONNOUSERSITE": "1",
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}
    if source is not None:
        env["PYTHONPATH"] = str(source / "src")
    r = subprocess.run(args, env=env, cwd=root, capture_output=True, timeout=10)
    after = target.read_bytes() if target.is_file() else None
    residual = tuple(sorted({p.name for p in root.iterdir()} - before - {"record.txt"}))
    return history.Observation(r.returncode, r.stdout, r.stderr, after, residual)


def literal_expected(name, root):
    if name == "large-feed-valid-tail":
        return (0, DOC, b"")
    if name == "large-feed-invalid-tail":
        return (3, b"", (
            "INPUT_CONTRACT_ERROR: bytes are not valid UTF-8\n"
            "DOCUMENT_SELECTION_ERROR: no admissible canonical facts for document "
            "mode 'NURSING_RECORD_TELEGRAPHIC' — cannot assemble a document\n"
        ).encode())
    if name == "invalid-seed-before-readable-malformed-feed":
        return (2, b"", (
            f"UNRESOLVED_POLICY: policy seed {str(root/'seed.json')!r} carries no terms — the"
            " empty veto set is only ever an APPROVED-BY-DEFERRAL state"
            " citing the durable owner decision (D7); a zero-term seed"
            " embodies no recorded owner decision\n"
        ).encode())
    if name == "unreadable-input-before-invalid-seed":
        return (2, b"", (
            f"clinical-compiler: error: cannot read input {str(root/'missing-input.jsonl')!r}: "
            "FileNotFoundError\n"
        ).encode())
    if name == "portable-invalid-mode-u31350":
        return (2, b"", MODE_DIAGNOSTIC)
    raise AssertionError(name)


def main():
    assert not sys.flags.optimize
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--scratch-parent", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--reference-only", action="store_true")
    modes.add_argument("--candidate", type=Path)
    parser.add_argument("--emit-linter-tests", type=Path, help="new .blood file directly inside scratch-parent")
    opts = parser.parse_args()
    reference = opts.reference.resolve(strict=True)
    verify_current(reference)
    vectors = linter_vectors(reference)
    backends = {
        "current-python": (
            [sys.executable, "-c", "from clinical_compiler.cli import main; raise SystemExit(main())"],
            reference
        )
    }
    if opts.candidate is not None:
        binary = opts.candidate.resolve(strict=True)
        raw = binary.read_bytes()
        assert os.access(binary, os.X_OK) and len(raw) == 612768
        assert raw[:6] == b"\x7fELF\x02\x01" and raw[18:20] == b"\x3e\x00"
        assert hashlib.sha256(raw).hexdigest() == ELF_SHA
        backends["native"] = ([str(binary)], None)
    padding = b" " * (1024 * 1024 + 1) + b"\n"
    good = history.row(72)
    cases = [
        history.Case("large-feed-valid-tail", padding + good),
        history.Case("large-feed-invalid-tail", good + padding + b"\xff\n"),
        history.Case("invalid-seed-before-readable-malformed-feed", b"{broken\n", EMPTY_SEED),
        history.Case("unreadable-input-before-invalid-seed", b"", EMPTY_SEED),
        history.Case("portable-invalid-mode-u31350", good, extra=("--mode", "\U00031350")),
    ]
    records = []
    scratch = opts.scratch_parent.resolve(strict=True)
    module = emit_linter_module(vectors)
    if opts.emit_linter_tests is not None:
        target = opts.emit_linter_tests
        assert target.parent.resolve(strict=True) == scratch and target.suffix == ".blood"
        with target.open("xb") as f:
            f.write(module)
    with tempfile.TemporaryDirectory(prefix="blood-pilot-closure-synthetic-", dir=scratch) as work:
        for name, (backend, source) in backends.items():
            for case in cases:
                root = Path(work) / name / case.name
                root.mkdir(mode=0o700, parents=True)
                observations = {}
                for surface in SURFACES:
                    if case.name == "unreadable-input-before-invalid-seed":
                        observations[surface] = check_missing(backend, source, root, surface)
                    else:
                        observations[surface] = history.run_case(case, backend, source, root, surface)
                expected = literal_expected(case.name, root)
                stdout = observations["stdout"]
                assert (stdout.rc, stdout.stdout) == expected[:2], (case.name, name, stdout.rc)
                historical_mode = name == "current-python" and case.name == "portable-invalid-mode-u31350"
                if not historical_mode:
                    assert stdout.stderr == expected[2], (case.name, name, stdout.stderr)
                else:
                    # Python's host repr/argparse differ by interpreter. Preserve this
                    # observation; the owner-approved experimental portable literal is
                    # a separate expectation, not generated from the Python oracle.
                    host_diagnostic = (
                        "clinical-compiler: error: argument --mode: invalid choice: "
                        + repr("\U00031350")
                        + " (choose from NURSING_RECORD_TELEGRAPHIC)\n"
                    ).encode("utf-8")
                    assert stdout.stderr == host_diagnostic
                assert not history.verify_publication(case, observations), (case.name, name)
                records.append({
                    "case": case.name, "backend": name,
                    "portable_literal_expected": not historical_mode,
                    "observations": {s: v.summary(root) for s, v in observations.items()},
                })
    print(json.dumps({"scope":"synthetic-historical-pilot-closure-proposal",
        "current_main":MAIN_COMMIT, "current_tree":MAIN_TREE,
        "python":sys.version.split()[0], "direct_linter_vectors":vectors,
        "direct_linter_count":len(vectors),
        "direct_python_calls":sum(1+len(v["aliases"]) for v in vectors),
        "native_linter_module_sha256":hashlib.sha256(module).hexdigest(),
        "native_linter":"NOT_RUN; source-only gate distinct from CLI ELF",
        "cases":len(cases), "invocations":len(records)*len(SURFACES),
        "native":"PASS_SCOPED_FIVE_CASES" if opts.candidate else "NOT_RUN",
        "observations":records}, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
