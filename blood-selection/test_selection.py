"""From repo root: uv run --no-sync python blood-selection/test_selection.py."""

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from clinical_compiler.core.ir import CanonicalClinicalFact, CanonicalClinicalIR
from clinical_compiler.core.types import (
    Certainty,
    ClinicalValue,
    Missingness,
    Provenance,
)
from clinical_compiler.passes.document_selection import (
    NURSING_RECORD_TELEGRAPHIC,
    run_document_selection,
)


def fact(field: str, ref: str) -> CanonicalClinicalFact:
    return CanonicalClinicalFact(
        clinical_fact_id=ref,
        field_id=field,
        value=ClinicalValue(
            value=72,
            certainty=Certainty.UNRESOLVED,
            missingness=Missingness.PRESENT,
            provenance=Provenance(source_kind="monitor", source_ref=ref),
        ),
        source_fact_refs=(ref,),
    )


class SelectionParity(unittest.TestCase):
    def test_selection(self) -> None:
        groups = [
            (),
            (fact("FC", "single"),),
            (fact("TA", "á"), fact("FC", "診"), fact("TA", "a")),
        ]
        modes = [
            NURSING_RECORD_TELEGRAPHIC,
            "",
            "other",
            "a'b",
            "ñ'\"\\\n\t\r",
            " \x00\x7f\xa0\u200b\u2029\U000f0000",
        ]
        with TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe"
            subprocess.run(
                ["blood", "build", "selection.main", "-o", probe],
                cwd=Path(__file__).parent,
                check=True,
            )
            for group in groups:
                facts = CanonicalClinicalIR(facts=group)
                ids = [f.clinical_fact_id for f in facts.facts]
                for mode in modes:
                    with self.subTest(ids=ids, mode=mode):
                        result = run_document_selection(facts, mode)
                        expected = ""
                        for doc in result.admitted:
                            expected += doc.document_mode + "\n"
                            for e in doc.entries:
                                expected += (
                                    f"{e.clinical_fact_ref}|{e.presentation_role}\n"
                                )
                        for d in result.diagnostics:
                            expected += f"{d.code}|{d.message}\n"
                        data = "|".join([mode, *ids]).encode()
                        actual = subprocess.check_output([probe], input=data)
                        self.assertEqual(actual, expected.encode())


if __name__ == "__main__":
    unittest.main()
