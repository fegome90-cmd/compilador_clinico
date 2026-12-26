"""Synthetic inputs only: the probe echoes records. From blood-feed/:

blood build
    PYTHONPATH=../src uv run --no-sync python test_lines.py
"""

import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from clinical_compiler.adapters import structured_feed

HERE = Path(__file__).parent


class FeedLines(unittest.TestCase):
    def compare(self, data: bytes) -> None:
        with patch.object(structured_feed.json, "loads", wraps=json.loads) as loads:
            expected = structured_feed.parse_feed(data)
        actual = subprocess.run(
            [HERE / "feed"], input=data, capture_output=True, timeout=10, check=False
        )
        if error := expected.diagnostic:
            loads.assert_not_called()
            self.assertEqual(actual.returncode, 3)
            self.assertEqual(actual.stdout, b"")
            self.assertEqual(
                actual.stderr, f"{error.code.value}\t{error.message}\n".encode()
            )
            return

        numbered = [
            (number, line)
            for number, line in enumerate(data.decode().splitlines(), 1)
            if line.strip()
        ]
        self.assertEqual(
            [call.args[0] for call in loads.call_args_list], [s for _, s in numbered]
        )
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual(actual.stderr, b"")
        self.assertEqual(
            actual.stdout, b"".join(f"{n}\t{s}\n".encode() for n, s in numbered)
        )

    def test_reference_feeds(self) -> None:
        reference = HERE.parent / "parity" / "python_reference.json"
        for case in json.loads(reference.read_bytes())["cases"]:
            with self.subTest(label=case["label"]):
                self.compare(case["input"].encode())

    def test_boundaries(self) -> None:
        whitespace = "".join(chr(i) for i in range(0x110000) if chr(i).isspace())
        for text in (
            "",
            whitespace,
            "\n".join(whitespace) + "\n{}",
            "a\nb\rc\r\nd\ve\ff\x1cg\x1dh\x1ei\x85j\u2028k\u2029l",
            '\r\n \t{"nota":"año 🩺"} \t\r\n\r\nno-json\n',
            "\ufeff{}\n\x00\t\n\u200b\n\u180e",
        ):
            with self.subTest(text=text):
                self.compare(text.encode())

    def test_read_through_eof(self) -> None:
        large = b'"' + b"a" * (1 << 20) + b'"\n'
        self.compare(large + b"{}")
        self.compare(large + b"\xff")

    def test_invalid_utf8_discards_prior_records(self) -> None:
        for bad in (
            b"\xff",
            b"\x80",
            b"\xc0\xaf",
            b"\xed\xa0\x80",
            b"\xf4\x90\x80\x80",
            b"\xe2\x82",
        ):
            with self.subTest(bad=bad):
                self.compare(b"{}\n" + bad)


if __name__ == "__main__":
    unittest.main()
