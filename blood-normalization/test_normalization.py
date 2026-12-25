"""Compare synthetic typed observations, never external feeds.

From the repository root with Blood 0.0.23 and Clang 18 on PATH:
    uv run --no-sync python blood-normalization/test_normalization.py
"""

import itertools
import json
import shutil
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from clinical_compiler.core.ir import SourceFactIR
from clinical_compiler.core.types import Certainty, Provenance
from clinical_compiler.passes.semantic_normalization import run_semantic_normalization


def fact(
    id: str,
    val: float | str | None,
    field: str = "FC",
    kind: str = "monitor",
    ref: str = "m",
    certainty: Certainty | None = None,
) -> SourceFactIR:
    return SourceFactIR(id, field, val, Provenance(kind, ref), certainty)


def q(x: object) -> str:
    return json.dumps(x, separators=(",", ":"))


def bits(v: float) -> int:
    return int.from_bytes(struct.pack(">d", v), "big")


def encode(fact: SourceFactIR) -> str:
    x = fact.raw_value
    if x is None:
        raw = ".Null"
    elif type(x) is int:
        raw = f'.Integer(std.bigint.BigInt.parse("{x}")?)'
    elif type(x) is float:
        raw = f".Decimal(std.f64.from_bits({bits(x)}u64))"
    elif isinstance(x, str):
        raw = f".Text({literal(x)})"
    else:
        raise TypeError(type(x))
    c = fact.source_asserted_certainty
    asserted = ".None" if c is None else f".Some({literal(c)})"
    return (
        f"Fact {{ id: {literal(fact.fact_id)}, field: {literal(fact.field_id)}, "
        f"raw: {raw}, kind: {literal(fact.provenance.source_kind)}, "
        f"origin: {literal(fact.provenance.source_ref)}, asserted: {asserted} }}"
    )


def literal(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def reference(facts: tuple[SourceFactIR, ...]) -> str:
    result = run_semantic_normalization(facts)
    out = ""
    for item in result.admitted:
        v = item.value
        x = v.value
        tok = (
            "null"
            if x is None
            else f"{type(x).__name__}:{bits(x) if type(x) is float else x}"
        )
        out += (
            "|".join(
                [
                    item.clinical_fact_id,
                    item.field_id,
                    q(tok),
                    v.certainty,
                    v.missingness,
                    q(v.provenance.source_kind),
                    q(v.provenance.source_ref),
                    q(item.source_fact_refs),
                ]
            )
            + "\n"
        )
    for d in result.diagnostics:
        out += "|".join([d.code, q(d.message), q(d.path)]) + "\n"
    return out


def examples() -> list[tuple[str, tuple[SourceFactIR, ...]]]:
    cases: list[tuple[str, tuple[SourceFactIR, ...]]] = [("empty", ())]
    for kind, certainty in itertools.product(
        ["monitor", "lab", "clinical_note"], [None, *Certainty]
    ):
        cases.append(("certainty", (fact("a", 72, kind=kind, certainty=certainty),)))
    a = fact("a", 72.0, kind="clinical_note", ref="ficha", certainty=Certainty.UNLIKELY)
    b = fact("b", 72, kind="lab", ref="lab1", certainty=Certainty.CONFIRMED)
    c = fact("c", 74)
    d = fact("d", "120/80", "TA")
    for name, group in [
        ("merge", [b, a]),
        ("integer-first", [fact("0", 72), a]),
        ("missing", [fact("r", None, "TA"), fact("s", None, "TA", "lab", "p")]),
        ("unicode", [fact("ñ", 72), fact("😀", 72), fact('a"\\', 72)]),
        ("mixed", [a, b, c, d]),
        ("three-readings", [a, c, fact("x", None)]),
        ("two-conflicts", [a, c, d, fact("z", None, "TA")]),
        ("text-conflict", [d, fact("r", "121/80", "TA")]),
        ("tied-origin", [fact("a", 72, ref="b"), a]),
        ("tied-kind", [fact("a", 72), fact("a", 72.0, kind="lab")]),
        ("tied-value", [fact("a", 72), fact("a", 72.0)]),
        ("signed-zero", [fact("a", 0.0), fact("a", -0.0)]),
        ("precision", [fact("a", 2**53 + 1), fact("b", float(2**53))]),
        ("two-admitted", [a, b, d]),
        ("null-and-present", [a, fact("b", None)]),
    ]:
        cases.extend((name, p) for p in itertools.permutations(group))

    for n in (2**63, -(2**63) - 1, 10**43):
        cases.append(("outside-i64", (fact("turno-63", n, ref="cama-ñ-42"),)))
    for sign in (1, -1):
        cases.append(("4300-digits", (fact("a", sign * (10**4300 - 1)),)))
        for magnitude in (2**63, 2**100 + 2**48, int(sys.float_info.max)):
            integer = sign * magnitude
            decimal = float(integer)
            neighbor = integer + sign
            for left, right in (
                (integer, integer),
                (integer, decimal),
                (decimal, integer),
                (integer, neighbor),
                (neighbor, decimal),
                (decimal, neighbor),
            ):
                cases.append(("large-pair", (fact("a", left), fact("b", right))))
    for value in (-0.0, 5e-324, 0.5):
        cases.append(("zero-comparison", (fact("a", 0), fact("b", value))))
    return cases


class NormalizationParity(unittest.TestCase):
    def test_typed_cases(self) -> None:
        cases = examples()
        self.assertEqual(len(cases), 155)
        source = [
            "namespace normalization",
            "pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError, std.Malformed } {",
        ]
        expected = []
        for i, (name, facts) in enumerate(cases):
            tag = f"#{i}:{name}"
            inputs = ",".join(map(encode, facts))
            source.append(f'    std.sys.Stdio.write_out("{tag}\\n")?')
            source.append(
                f"    std.sys.Stdio.write_out(serialize(normalize([{inputs}])))?"
            )
            expected.append(tag + "\n" + reference(facts))
        source.append("}")
        with TemporaryDirectory() as tmp:
            for file in Path(__file__).parent.glob("*.blood"):
                shutil.copy(file, tmp)
            Path(tmp, "cases.blood").write_text(
                "\n".join(source) + "\n", encoding="utf-8"
            )
            subprocess.run(
                ["blood", "build", "normalization.main", "-o", "probe"],
                cwd=tmp,
                check=True,
            )
            actual = subprocess.check_output(["./probe"], cwd=tmp)
        self.assertEqual(
            actual.splitlines(True), "".join(expected).encode().splitlines(True)
        )


if __name__ == "__main__":
    unittest.main()
