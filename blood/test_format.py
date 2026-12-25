"""Differential tests only. Blood receives no JSON, document bytes or real data."""

import json
import subprocess
import sys
import unittest
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

from clinical_compiler import pipeline
from clinical_compiler.adapters.contract import CONTRACT
from clinical_compiler.adapters.seed import (
    DEFERRED_BY_OWNER_DECISION,
    approved_empty_by_deferral,
)
from clinical_compiler.core.ir import (
    CanonicalClinicalFact,
    CanonicalClinicalIR,
    DocumentEntry,
    DocumentIR,
)
from clinical_compiler.core.types import (
    Certainty,
    ClinicalValue,
    Missingness,
    Provenance,
)
from clinical_compiler.passes.document_selection import NURSING_RECORD_TELEGRAPHIC
from clinical_compiler.renderers.deterministic import (
    CANONICAL_BREAKING_CHARACTERS,
    render_document,
)

HERE = Path(__file__).resolve().parent
GOLD = HERE.parent / "tests/golden"
POLICY = approved_empty_by_deferral(DEFERRED_BY_OWNER_DECISION)


def columns(ir: CanonicalClinicalIR) -> tuple[bytes, ...]:
    rows: list[tuple[str, ...]] = []
    uncovered = set(CONTRACT)
    for fact in ir.facts:
        uncovered.discard(fact.field_id)
        value = fact.value
        rows.append(
            (
                "fact",
                fact.field_id,
                fact.clinical_fact_id,
                str(value.value) if value.missingness is Missingness.PRESENT else "",
                value.missingness.value,
                value.provenance.source_kind,
                value.provenance.source_ref,
            )
        )
    for field in uncovered:
        rows.append(("uncovered", field))
    return tuple(("\t".join(row) + "\n").encode() for row in rows)


def blood(data: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [HERE / "telegraphic"], input=data, capture_output=True, timeout=10, check=False
    )


class FormatTests(unittest.TestCase):
    def compare(self, feed: bytes, expected: bytes | None = None) -> None:
        request = pipeline.CompileRequest(feed, NURSING_RECORD_TELEGRAPHIC, POLICY)
        with patch.object(pipeline, "render_document", wraps=render_document) as render:
            result = pipeline.run(request)
        self.assertFalse(result.diagnostics)
        self.assertTrue(result.document)
        if expected is not None:
            self.assertEqual(result.document, expected)
        render.assert_called_once()
        self.compare_orders(render.call_args.args[1], result.document)

    def compare_orders(self, ir: CanonicalClinicalIR, expected: bytes) -> None:
        rows = columns(ir)
        for order in permutations(rows):
            with self.subTest(order=order):
                actual = blood(b"".join(order))
                self.assertEqual(actual.returncode, 0, actual.stderr)
                self.assertEqual(actual.stdout, expected)

    def test_golden(self) -> None:
        for case in ("pc1_unassessed_fc", "pc2_assessed_absence_ta", "standard_mixed"):
            with self.subTest(case=case):
                feed = (GOLD / f"scenarios/{case}.input.jsonl").read_bytes()
                expected = (GOLD / f"independent/{case}.expected.txt").read_bytes()
                self.assertEqual(
                    expected, (GOLD / f"scenarios/{case}.document.txt").read_bytes()
                )
                self.compare(feed, expected)
                if case == "standard_mixed":
                    self.compare(
                        b"".join(reversed(feed.splitlines(keepends=True))), expected
                    )
                    self.compare(
                        feed.replace(b"m-3", "ñ-診".encode()),
                        expected.replace(b"m-3", "ñ-診".encode()),
                    )

    def test_numbers(self) -> None:
        for value in (-0.0, 5e-324, sys.float_info.max, 10**100):
            with self.subTest(value=value):
                self.compare(record("FC", value))

    def test_repeated_field(self) -> None:
        self.compare(record("FC", 72) + record("FC", 72, fact_id="other"))

    def test_same_field_orders_by_clinical_id_not_provenance(self) -> None:
        # Normalization coalesces equal readings, so exercise the renderer directly.
        facts = CanonicalClinicalIR(
            tuple(
                CanonicalClinicalFact(
                    clinical_fact_id=key,
                    field_id="FC",
                    value=ClinicalValue(
                        72,
                        Certainty.CONFIRMED,
                        Missingness.PRESENT,
                        Provenance("monitor", ref),
                    ),
                    source_fact_refs=(ref,),
                )
                for key, ref in (("診", "a"), ("é", "b"), ("e", "z"))
            )
        )
        document = DocumentIR(
            NURSING_RECORD_TELEGRAPHIC,
            tuple(
                DocumentEntry(fact.clinical_fact_id, "telegraphic_entry")
                for fact in facts.facts
            ),
        )
        result = render_document(document, facts)
        self.assertFalse(result.diagnostics)
        self.compare_orders(facts, result.admitted[0])

    def test_rejected_feeds_never_yield_a_document(self) -> None:
        valid = record("FC", 72)
        self.reject(valid + record("FC", 73, fact_id="other"))
        for char in sorted(CANONICAL_BREAKING_CHARACTERS):
            with self.subTest(char=char):
                self.reject(valid + record("TA", "120" + char + "/80"))
                self.reject(valid + record("TA", "120/80", ref="m" + char + "1"))

    def reject(self, feed: bytes) -> None:
        result = pipeline.run(
            pipeline.CompileRequest(feed, NURSING_RECORD_TELEGRAPHIC, POLICY)
        )
        self.assertTrue(result.diagnostics)
        self.assertIsNone(result.document)

    def test_bad_transport_never_writes_a_prefix(self) -> None:
        fact = b"fact\tTA\tid\tx\tpresent\tmonitor\t"
        for tail in (
            b"fact\tTA\n",
            b"fact\tTA\t\tx\tpresent\tmonitor\tm\n",
            b"fact\tTA\tid\tx\tbogus\tmonitor\tm\n",
            fact,
            fact + b"m",
            fact + b"\n",
            fact + b"m\r\n",
            b"uncovered\tTA",
            b"uncovered\t\n",
            b"fact\tTA\tid\tx\tpresent\t\tm\n",
            b"\xff\n",
        ):
            with self.subTest(tail=tail):
                actual = blood(b"uncovered\tFC\n" + tail)
                self.assertNotEqual(actual.returncode, 0)
                self.assertEqual(actual.stdout, b"")


def record(
    field: str, value: str | float, *, fact_id: str = "", ref: str = "m"
) -> bytes:
    row = {
        "fact_id": fact_id or field,
        "field_id": field,
        "raw_value": value,
        "provenance": {"source_kind": "monitor", "source_ref": ref},
    }
    return (json.dumps(row) + "\n").encode()


if __name__ == "__main__":
    unittest.main()
