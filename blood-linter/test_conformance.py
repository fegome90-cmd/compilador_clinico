"""Run after blood build: PYTHONPATH=src python3 blood-linter/test_conformance.py."""

import subprocess
import unittest
from itertools import product
from pathlib import Path

from clinical_compiler.adapters.contract import ALLOWED_SOURCE_KINDS, CONTRACT
from clinical_compiler.core.types import Missingness
from clinical_compiler.linter.conformance import (
    LINTER_CANONICAL_BREAKING_CHARACTERS,
    lint_conformance,
)

HERE = Path(__file__).resolve().parent
MODE = "NURSING_RECORD_TELEGRAPHIC"


class Parity(unittest.TestCase):
    def compare(self, data: bytes, mode: str = MODE) -> None:
        expected = lint_conformance(data, mode)
        actual = subprocess.run(
            [HERE / "conformance", mode],
            input=data,
            capture_output=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(actual.returncode, 10 if expected.diagnostics else 0)
        self.assertEqual(actual.stdout, b"".join(expected.admitted))
        self.assertEqual(
            actual.stderr,
            b"".join(
                f"{d.code.value}\t{d.message}\n".encode() for d in expected.diagnostics
            ),
        )

    def test_golden_and_mutations(self) -> None:
        files = sorted((HERE.parent / "tests/golden").glob("*/*.txt"))
        self.assertTrue(files)
        for path in files:
            data = path.read_bytes()
            self.assertEqual(lint_conformance(data, MODE).admitted, (data,))
            for variant in (
                data,
                data[:-1],
                data + b"\n",
                data * 2,
                data.replace(b"\n", b"\r\n"),
            ):
                with self.subTest(path=path, variant=variant):
                    self.compare(variant)

    def test_byte_invariants_and_mode_precedence(self) -> None:
        for data in (
            b"",
            b"\n",
            b"\r\xff",
            b"\xed\xa0\x80\n",
            b"\xc0\x80\n",
            b"\xf0\x90",
        ):
            for mode in (MODE, "otra'\n", ""):
                with self.subTest(data=data, mode=mode):
                    self.compare(data, mode)

    def test_vocabulary(self) -> None:
        for field, token, kind in product(
            CONTRACT,
            [*Missingness, "invalid"],
            [*sorted(ALLOWED_SOURCE_KINDS), "other", ""],
        ):
            glyph = {
                "not_assessed": "unknown",
                "present": "a: [b] [present]",
            }.get(token, token)
            source = f" [{kind} n [a]]" if kind else ""
            line = f"{field}: {glyph} [{token}]{source}\n"
            with self.subTest(line=line):
                self.compare(line.encode())

    def test_order_and_grammar(self) -> None:
        for line in (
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
        ):
            with self.subTest(line=line):
                self.compare(f"{line}\n\n{line}\n{line}\n".encode())

    def test_frozen_breakers(self) -> None:
        for c in sorted(LINTER_CANONICAL_BREAKING_CHARACTERS):
            with self.subTest(code=ord(c)):
                self.compare(
                    f"FC: a{c} [present] [lab x]\nTA: 1 [present] [lab {c}]\n".encode()
                )
                self.compare(f"X: a{c}\t [missing] [other ]\nX: b [invalid]\n".encode())


if __name__ == "__main__":
    unittest.main()
