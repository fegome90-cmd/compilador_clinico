"""Run with PYTHONPATH=../src python3 test_admissibility.py (Blood 0.0.23)."""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from clinical_compiler.core.ir import CanonicalClinicalFact
from clinical_compiler.core.types import (
    Certainty,
    ClinicalValue,
    Missingness,
    Provenance,
)
from clinical_compiler.passes.admissibility import run_admissibility

ROOT = Path(__file__).resolve().parent


def fact(
    key: str,
    value: str | float | None,
    refs: tuple[str, ...] = ("a",),
    certainty: Certainty = Certainty.UNRESOLVED,
) -> CanonicalClinicalFact:
    presence = Missingness.MISSING if value is None else Missingness.PRESENT
    clinical = ClinicalValue(
        value, certainty, presence, Provenance("clinical_note", "n")
    )
    return CanonicalClinicalFact(key, "TA", clinical, refs)


def literal(value: str | tuple[str, ...]) -> str:
    return json.dumps(value, ensure_ascii=False)


class AdmissibilityParity(unittest.TestCase):
    @unittest.skipUnless(sys.version_info[:2] == (3, 11), "Unicode 14 baseline")
    def test_printable_boundaries(self) -> None:
        table = (ROOT / "printable.blood").read_text().split(" = [")[1]
        edges = [int(x) for x in re.findall(r"\d+", table.split("]")[0])]
        self.assertEqual(
            edges,
            [
                i
                for i in range(128, 0x110000)
                if chr(i).isprintable() != chr(i - 1).isprintable()
            ],
        )

    def test_parity(self) -> None:
        source = [
            "namespace admissibility",
            """fn emit(id: str, errors: Vec<Diagnostic>) needs { std.sys.Stdio } fails { std.sys.IoError } {
                if errors.is_empty() { std.sys.Stdio.write_out("keep|$id\\n")? }
                for d in errors {
                    let path = match d.path { .Some(p) => p.clone(), .None => "null" }
                    std.sys.Stdio.write_out("${d.code}|${d.message}|$path\\n")?
                }
            }""",
            "pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {",
        ]
        expected = []
        cases = [
            (fact("TA", "120/80", ("a", "b")), ("120/80",)),
            (fact("missing", None), ("", "None")),
            (fact("int", 72), ("72",)),
            (fact("float", 72.5), ("", "72")),
            (fact("empty", ""), ("",)),
            (fact("case", "Duda"), ("duda",)),
            (fact("absent", "duda", ()), ("duda",)),
            (fact("partial", None, ("ñ", "a", "z", "z", "😀")), ()),
            (fact("ok", "duda"), ()),
            (fact("both", "normal", ("b", "a")), ("veto",)),
            (fact("empty-refs", "normal", ()), ()),
            (fact("a'b", "x'y", ("a'\"\\", "\n\r\t")), ("x'y",)),
            (fact("é", "ñ😀á", ("😀", "á")), ("😀", "ñ", "á")),
            (fact("control", "\u00a0", ("\u200b", "\U000f0000")), ("\u00a0",)),
        ]
        for certainty in Certainty:
            item = fact(certainty.value, "posible duda", ("z", "b", "ñ"), certainty)
            cases.extend([(item, ("posible", "duda")), (item, ("duda", "posible"))])

        for item, terms in cases:
            for sources in (("a", "b"), ()):
                key = literal(item.clinical_fact_id)
                value = item.value.value
                text = f".Some({literal(value)})" if isinstance(value, str) else ".None"
                refs = literal(item.source_fact_refs)
                source.append(
                    f"emit({key}, check_fact({key}, {text}, {refs}, "
                    f"{literal(terms)}, {literal(sources)}))?"
                )
                result = run_admissibility(
                    (item,), frozenset(terms), frozenset(sources)
                )
                expected.extend(f"keep|{f.clinical_fact_id}\n" for f in result.admitted)
                expected.extend(
                    f"{d.code}|{d.message}|{json.dumps(d.path)}\n"
                    for d in result.diagnostics
                )
        source.append("}")
        with TemporaryDirectory() as tmp:
            for file in ROOT.glob("*.blood"):
                shutil.copy(file, tmp)
            Path(tmp, "probe.blood").write_text("\n".join(source), encoding="utf-8")
            subprocess.run(
                ["blood", "build", "admissibility.main", "-o", "probe"],
                cwd=tmp,
                check=True,
            )
            actual = subprocess.check_output(["./probe"], cwd=tmp)
        self.assertEqual(
            actual.splitlines(True), "".join(expected).encode().splitlines(True)
        )


if __name__ == "__main__":
    unittest.main()
