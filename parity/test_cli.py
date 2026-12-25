"""Replay synthetic Python CLI observations without importing the compiler.

    uv run --no-sync python -m unittest parity.test_cli
    CLINICAL_CLI=/path/to/blood-compiler python -m unittest parity.test_cli

The candidate must accept the same compile, --policy-seed and --output arguments.
Exit codes 7 and 10 require internal faults and are not CLI replay cases.
"""

import hashlib
import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class ClinicalParity(unittest.TestCase):
    def test_reference(self) -> None:
        reference = Path(__file__).with_name("python_reference.json")
        cases = json.loads(reference.read_bytes())["cases"]
        self.assertEqual(len({case["label"] for case in cases}), 11)
        self.assertEqual(sum(case["exit"] == 0 for case in cases), 3)
        self.assertEqual(sum(case["exit"] != 0 for case in cases), 8)

        executable = os.environ.get("CLINICAL_CLI", "clinical-compiler")
        for case in cases:
            with self.subTest(case=case["label"]), TemporaryDirectory() as tmp:
                feed = Path(tmp) / "input.jsonl"
                feed.write_bytes(case["input"].encode("utf-8"))
                command = [executable, "compile", str(feed)]
                if case["policy_seed"] is not None:
                    seed = Path(tmp) / "seed.json"
                    seed.write_bytes(case["policy_seed"].encode("utf-8"))
                    command.extend(["--policy-seed", str(seed)])

                document = case["stdout"].encode("utf-8")
                diagnostics = case["stderr"].encode("utf-8")
                if case["exit"]:
                    self.assertEqual(document, b"")
                    self.assertTrue(diagnostics)
                else:
                    self.assertTrue(document)

                result = subprocess.run(
                    command, capture_output=True, timeout=10, check=False
                )
                self.assertEqual(result.returncode, case["exit"], result.stderr)
                self.assertEqual(result.stdout, document)
                self.assertEqual(result.stderr, diagnostics)
                self.assertEqual(
                    hashlib.sha256(result.stdout).hexdigest(), case["stdout_sha256"]
                )

                target = Path(tmp) / "record.txt"
                previous = b"existing document\n"
                target.write_bytes(previous)
                result = subprocess.run(
                    [*command, "--output", str(target)],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(result.returncode, case["exit"], result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(result.stderr, diagnostics)
                self.assertEqual(
                    target.read_bytes(), previous if case["exit"] else document
                )
