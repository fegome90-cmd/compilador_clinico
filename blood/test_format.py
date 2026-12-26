"""Differential tests only. Blood receives no JSON, document bytes or real data."""

import json
import math
import random
import struct
import subprocess
import sys
import unittest
from itertools import permutations, product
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


def bits(value: float) -> int:
    return int.from_bytes(struct.pack(">d", value), "big")


def encode_value(value: ClinicalValue) -> str:
    """Send typed payloads, never Python's decimal glyphs."""
    if value.missingness is not Missingness.PRESENT:
        return ""
    raw = value.value
    if type(raw) is int:
        return f"i{raw:x}"
    if type(raw) is float:
        return f"f{bits(raw)}"
    if type(raw) is str:
        return "s" + raw
    raise TypeError(type(raw))


def numeric_cases() -> list[int | float]:
    # Renderer only: nonfinite patterns are not clinical admission tests.
    examples = (
        0.0,
        -0.0,
        1.0,
        0.1,
        1e-4,
        1e-5,
        1e-9,
        1e15,
        1e16,
        1e23,
        5e-324,
        sys.float_info.min,
        sys.float_info.max,
        math.inf,
        -math.inf,
        math.nan,
    )
    patterns = {bits(x) for x in examples}
    for exponent in range(2047):
        for offset in (-1, 0, 1, 2**51, 2**52 - 1):
            pattern = (exponent << 52) + offset
            if pattern >= 0:
                patterns.update((pattern, pattern | (1 << 63)))
    for power in range(-323, 309):
        pattern = bits(float(f"1e{power}"))
        patterns.update((pattern - 1, pattern, pattern + 1))
    rng = random.Random(7)
    patterns.update(rng.getrandbits(64) for _ in range(100_000))
    values: list[int | float] = [
        0,
        1,
        -1,
        2**53 + 1,
        -(2**63),
        2**63,
        2**64,
        10**100,
        -(10**100),
        10**4300 - 1,
    ]
    values.extend(
        struct.unpack(">d", p.to_bytes(8, "big"))[0] for p in sorted(patterns)
    )
    return values


def columns(ir: CanonicalClinicalIR) -> tuple[bytes, ...]:
    rows: list[tuple[str, ...]] = [("field", field) for field in CONTRACT]
    for fact in ir.facts:
        value = fact.value
        rows.append(
            (
                "fact",
                fact.field_id,
                fact.clinical_fact_id,
                encode_value(value),
                value.missingness.value,
                value.provenance.source_kind,
                value.provenance.source_ref,
            )
        )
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
        if not result.document:
            self.fail("Expected a non-empty Python document")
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
        for value in (-0.0, 5e-324, sys.float_info.max, 10**100, -255, 1e-5, 1e16):
            with self.subTest(value=value):
                self.compare(record("FC", value))

    def test_numeric_renderer_parity(self) -> None:
        values = numeric_cases()
        self.assertEqual(len(values), 118_281)
        # Bound each request below the 1 MiB transport limit.
        for start in range(0, len(values), 4096):
            with self.subTest(start=start):
                facts = CanonicalClinicalIR(
                    tuple(
                        CanonicalClinicalFact(
                            clinical_fact_id=str(index),
                            field_id="FC",
                            value=ClinicalValue(
                                value,
                                Certainty.CONFIRMED,
                                Missingness.PRESENT,
                                Provenance("monitor", "m"),
                            ),
                            source_fact_refs=("m",),
                        )
                        for index, value in enumerate(values[start : start + 4096])
                    )
                )
                expected = self.render_facts(facts)
                actual = blood(b"".join(columns(facts)))
                self.assertEqual(actual.returncode, 0, actual.stderr)
                self.assertEqual(actual.stdout, expected)

    def test_bad_numeric_payloads_never_write_a_prefix(self) -> None:
        for payload in ("x", "i", "i-z", "f", "f-1", f"f{2**64}"):
            with self.subTest(payload=payload):
                row = f"fact\tFC\tid\t{payload}\tpresent\tmonitor\tm\n"
                actual = blood(b"field\tFC\n" + row.encode())
                self.assertNotEqual(actual.returncode, 0)
                self.assertEqual(actual.stdout, b"")

    def test_contract_coverage(self) -> None:
        # No fact vs. each explicit state, including a completely empty IR.
        states = (None, *Missingness)
        values = {"FC": 72, "TA": "120/80"}
        for combination in product(states, repeat=len(CONTRACT)):
            with self.subTest(states=combination):
                facts = CanonicalClinicalIR(
                    tuple(
                        CanonicalClinicalFact(
                            clinical_fact_id=field,
                            field_id=field,
                            value=ClinicalValue(
                                values[field] if state is Missingness.PRESENT else None,
                                Certainty.CONFIRMED,
                                state,
                                Provenance("monitor", "m"),
                            ),
                            source_fact_refs=("m",),
                        )
                        for field, state in zip(CONTRACT, combination, strict=True)
                        if state is not None
                    )
                )
                self.compare_orders(facts, self.render_facts(facts))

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
        self.compare_orders(facts, self.render_facts(facts))

    def render_facts(self, facts: CanonicalClinicalIR) -> bytes:
        document = DocumentIR(
            NURSING_RECORD_TELEGRAPHIC,
            tuple(
                DocumentEntry(fact.clinical_fact_id, "telegraphic_entry")
                for fact in facts.facts
            ),
        )
        result = render_document(document, facts)
        self.assertFalse(result.diagnostics)
        return result.admitted[0]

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
        fact = b"fact\tTA\tid\tsx\tpresent\tmonitor\t"
        for tail in (
            b"fact\tTA\n",
            b"fact\tTA\t\tsx\tpresent\tmonitor\tm\n",
            b"fact\tTA\tid\tsx\tbogus\tmonitor\tm\n",
            fact,
            fact + b"m",
            fact + b"\n",
            fact + b"m\r\n",
            b"field\tTA",
            b"field\t\n",
            b"field\tFC\n",
            b"uncovered\tTA\n",
            b"fact\tother\tid\tsx\tpresent\tmonitor\tm\n",
            b"fact\tTA\tid\tsx\tpresent\t\tm\n",
            b"\xff\n",
        ):
            with self.subTest(tail=tail):
                actual = blood(b"field\tFC\nfield\tTA\n" + tail)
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
