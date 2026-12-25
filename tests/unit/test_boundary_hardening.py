"""Boundary regressions for synthetic R1 observations only.

These unittest cases are discoverable by the existing pytest gate and can
also be replayed in a stdlib-only checkout. No real records or network.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import clinical_compiler
from clinical_compiler.adapters.contract import map_record
from clinical_compiler.core.diagnostics import DiagnosticCode
from clinical_compiler.core.ir import (
    CanonicalClinicalFact,
    CanonicalClinicalIR,
    DocumentEntry,
    DocumentIR,
    SourceFactIR,
)
from clinical_compiler.core.types import (
    Certainty,
    ClinicalValue,
    Missingness,
    Provenance,
)
from clinical_compiler.linter.conformance import lint_conformance
from clinical_compiler.passes.input_validation import run_input_validation
from clinical_compiler.renderers.deterministic import render_document

_MODE = "NURSING_RECORD_TELEGRAPHIC"
_PRIOR = b"existing synthetic document\n"
_SOURCE = Path(clinical_compiler.__file__).resolve().parents[1]


def _record(
    value: object, field: str = "FC", ref: str = "synthetic-source"
) -> dict[str, object]:
    return {
        "fact_id": "synthetic-id",
        "field_id": field,
        "raw_value": value,
        "provenance": {"source_kind": "monitor", "source_ref": ref},
    }


def _line(value: object, field: str = "FC", ref: str = "synthetic-source") -> bytes:
    return json.dumps(_record(value, field, ref), ensure_ascii=True).encode() + b"\n"


class TestBoundaryHardening(unittest.TestCase):
    def _cli(
        self, data: bytes, expected: int, diagnostic: bytes = b"",
        seed: bytes | None = None, forbidden: tuple[bytes, ...] = (),
    ) -> bytes:
        with tempfile.TemporaryDirectory(prefix="clinical-boundary-synthetic-") as tmp:
            directory = Path(tmp)
            feed = directory / "feed.jsonl"
            feed.write_bytes(data)
            target = directory / "doc.txt"
            target.write_bytes(_PRIOR)
            command = [
                sys.executable, "-c",
                "from clinical_compiler.cli import main; raise SystemExit(main())",
                "compile", str(feed),
            ]
            if seed is not None:
                policy = directory / "seed.json"
                policy.write_bytes(seed)
                command.extend(["--policy-seed", str(policy)])
            environment = {
                "HOME": str(directory),
                "PATH": os.defpath,
                "PYTHONPATH": str(_SOURCE),
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONNOUSERSITE": "1",
            }
            plain = subprocess.run(
                command, env=environment, capture_output=True, timeout=10, check=False
            )
            written = subprocess.run(
                [*command, "--output", str(target)], env=environment,
                capture_output=True, timeout=10, check=False
            )
            self.assertEqual(plain.returncode, expected)
            self.assertEqual(written.returncode, expected)
            self.assertEqual(written.stdout, b"")
            self.assertEqual(written.stderr, plain.stderr)
            if expected:
                self.assertEqual(plain.stdout, b"")
                self.assertIn(diagnostic, plain.stderr)
                for term in forbidden:
                    self.assertNotIn(term, plain.stderr)
                self.assertEqual(target.read_bytes(), _PRIOR)
            else:
                self.assertEqual(plain.stderr, b"")
                self.assertTrue(plain.stdout)
                self.assertEqual(target.read_bytes(), plain.stdout)
            self.assertEqual(sorted(item.name for item in directory.iterdir()),
                             ["doc.txt", "feed.jsonl"] +
                             (["seed.json"] if seed is not None else []))
            return plain.stdout

    def test_duplicate_record_keys_are_rejected_before_mapping(self) -> None:
        normal = _line(72)
        cases = (
            normal.replace(b'"raw_value": 72', b'"raw_value": 61, "raw_value": 91'),
            normal.replace(b'"raw_value": 72', b'"raw_value": 61, "raw_\\u0076alue": 91'),
            normal.replace(b'"source_ref": "synthetic-source"',
                           b'"source_ref": "synthetic-a", "source_ref": "synthetic-b"'),
        )
        for case in cases:
            with self.subTest(case=case):
                self._cli(case, 3, b"INPUT_CONTRACT_ERROR",
                          forbidden=(b"synthetic-source", b"synthetic-a", b"synthetic-b"))
        self._cli(_line("120/80", "TA") + cases[0], 3, b"INPUT_CONTRACT_ERROR")

    def test_duplicate_seed_key_does_not_override_veto(self) -> None:
        data = _line("synthetic-veto", "TA")
        self._cli(data, 6, b"POLICY_VIOLATION", b'{"terms":["synthetic-veto"]}')
        for key in (b"terms", b"ter\\u006ds"):
            with self.subTest(key=key):
                seed = b'{"terms":["synthetic-veto"],"' + key + b'":["other"]}'
                self._cli(data, 2, b"UNRESOLVED_POLICY", seed,
                          forbidden=(b"synthetic-veto", b"other"))
        self._cli(data, 2, b"UNRESOLVED_POLICY", b'{"terms":["allowed",NaN]}')

    def test_nonfinite_json_and_overflow_are_rejected(self) -> None:
        for token in (b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(token=token):
                self._cli(_line(72).replace(b'"raw_value": 72', b'"raw_value": '+token),
                          3, b"INPUT_CONTRACT_ERROR")
        for token in (b"1e999", b"-1e999"):
            with self.subTest(token=token):
                self._cli(_line(72).replace(b'"raw_value": 72', b'"raw_value": '+token),
                          4, b"TYPE_ERROR")

    def test_admission_and_renderer_reject_nonfinite_float(self) -> None:
        provenance = Provenance("monitor", "synthetic-source")
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                mapped = map_record(_record(value))
                self.assertIsNone(mapped.fact)
                self.assertIsNotNone(mapped.diagnostic)
                if mapped.diagnostic is not None:
                    self.assertEqual(mapped.diagnostic.code, DiagnosticCode.TYPE_ERROR)
                validation = run_input_validation((
                    SourceFactIR("synthetic-id", "FC", value, provenance),
                ))
                self.assertEqual(validation.admitted, ())
                self.assertEqual(tuple(d.code for d in validation.diagnostics),
                                 (DiagnosticCode.TYPE_ERROR,))
                fact = CanonicalClinicalFact(
                    "synthetic-canon", "FC",
                    ClinicalValue(value, Certainty.UNRESOLVED, Missingness.PRESENT, provenance),
                    ("synthetic-id",),
                )
                document = DocumentIR(_MODE, (DocumentEntry("synthetic-canon", "telegraphic_entry"),))
                rendered = render_document(document, CanonicalClinicalIR((fact,)))
                self.assertEqual(rendered.admitted, ())
                self.assertEqual(tuple(d.code for d in rendered.diagnostics),
                                 (DiagnosticCode.RENDER_ERROR,))

    def test_finite_value_contract_and_benign_brackets_unchanged(self) -> None:
        for value, glyph in ((-0.0, "-0.0"), (72.5, "72.5"), (10**400, str(10**400))):
            with self.subTest(value=value):
                expected = (f"FC: {glyph} [present] [monitor synthetic-source]\n"
                            "TA: unknown [not_assessed]\n").encode()
                self.assertEqual(self._cli(_line(value), 0), expected)
        # Values deliberately keep bracket/colon syntax; ordinary brackets in ref
        # are not the ambiguous terminal delimiter grammar.
        self.assertEqual(
            self._cli(_line("x: [present] [lab old]", "TA", "nota-ñ [3] (rev 2)"), 0),
            ("FC: unknown [not_assessed]\nTA: x: [present] [lab old] [present] "
             "[monitor nota-ñ [3] (rev 2)]\n").encode()
        )

    def test_ambiguous_provenance_fails_before_publication(self) -> None:
        for ref in (
            "synthetic-source] [present] [lab fake-source",
            "[present] [lab fake-source",
            "synthetic [present] [lab fake-source",
            "synthetic [not_assessed",
        ):
            with self.subTest(ref=ref):
                self._cli(_line("synthetic-value", "TA", ref), 9, b"RENDER_ERROR",
                          forbidden=(b"fake-source", b"synthetic-value"))

    def test_linter_requires_canonical_complete_document(self) -> None:
        cases = (
            b"FC: 72 [present] [monitor synthetic-ref]\n",
            b"TA: unknown [not_assessed]\nFC: 72 [present] [monitor synthetic-ref]\n",
            (b"FC: unknown [not_assessed] [monitor synthetic-ref]\n"
             b"TA: 120/80 [present] [monitor synthetic-ref]\n"),
        )
        for document in cases:
            with self.subTest(document=document):
                result = lint_conformance(document, _MODE)
                self.assertEqual(result.admitted, ())
                self.assertTrue(result.diagnostics)
                self.assertTrue(all(d.code is DiagnosticCode.LINT_FAILURE
                                    for d in result.diagnostics))
        complete = (
            b"FC: unknown [not_assessed]\n"
            b"TA: 120/80 [present] [monitor synthetic-ref]\n"
        )
        result = lint_conformance(complete, _MODE)
        self.assertEqual(result.admitted, (complete,))
        self.assertEqual(result.diagnostics, ())
