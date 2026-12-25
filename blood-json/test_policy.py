"""Compare synthetic seed resolutions and rejection diagnostics, not admission."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from clinical_compiler.adapters.seed import (
    DEFERRED_BY_OWNER_DECISION,
    approved_empty_by_deferral,
    load_policy_seed,
)

HERE = Path(__file__).resolve().parent


def cases():
    # Distinct seed inputs from the policy pilot, independent of feed contents.
    yield None
    yield "missing"
    yield "directory"
    yield b"\xff"
    for text in (
        "",
        "{",
        "not json",
        '{"terms": [}',
        '{"terms": ["á",]}',
        '{"terms" 1}',
        '{"terms": [1 2]}',
        "{}{}",
        '"abc',
        '"a\x01"',
        r'"\q"',
        r'"\uqqqq"',
        "\ufeff{}",
        '{\r\n"x":}',
        "{}",
        "[]",
        "null",
        '{"terms":[],"x":1}',
        '{"terms":"x"}',
        '{"terms":null}',
        '{"terms":[],"terms":["alpha"]}',
        r'{"t\u0065rms":["🧪","\ud83e\uddea"]}',
        '{"terms":["ok"],"terms":[]}',
        '{"terms":["🧪",\r"á",]}',
        '{"terms":[1]}',
        '{"terms":[""]}',
        '{"terms":["73"],"otro":0}',
        '{"terms":"73"}',
    ):
        yield text.encode()
    for terms in (
        [],
        ["ok", "", 1],
        ["Alpha"],
        ["Ázu"],
        ["alpha", "zeta"],
        ["zeta", "alpha", "alpha"],
        [" "],
        ["7", "null"],
        ["ok", "ok", False],
        ["a\x00b", "\n", "\\", "á", "á", "🧪"],
    ):
        yield json.dumps({"terms": terms}).encode()
    for value in (1, 1.2, True, None, [], {}):
        yield json.dumps({"terms": ["ok", value, ""]}).encode()


class PolicyParity(unittest.TestCase):
    def test_seed(self):
        with TemporaryDirectory() as tmp:
            binary = Path(tmp, "probe")
            subprocess.run(
                ["blood", "build", "policy_probe.main", "-o", binary],
                cwd=HERE,
                check=True,
            )
            Path(tmp, "directory").mkdir()
            feed = Path(tmp, "feed")
            feed.write_bytes(b"\xff")
            for raw in cases():
                with self.subTest(seed=raw):
                    if isinstance(raw, bytes):
                        path = Path(tmp, "seed's.json")
                        path.write_bytes(raw)
                        args = [f"{tmp}//./{path.name}"]
                    elif raw is None:
                        args = []
                    else:
                        args = [str(Path(tmp, raw))]
                    result = (
                        load_policy_seed(args[0])
                        if args
                        else approved_empty_by_deferral(DEFERRED_BY_OWNER_DECISION)
                    )
                    actual = subprocess.run(
                        [binary, *args],
                        capture_output=True,
                        check=False,
                        timeout=5,
                        env={"PATH": "/nonexistent"},
                    )
                    if result.is_resolved:
                        expected = (result.deferral_reference or "").encode()
                        for term in sorted(result.terms):
                            data = term.encode()
                            expected += str(len(data)).encode() + b":" + data
                        self.assertEqual(
                            (actual.returncode, actual.stdout, actual.stderr),
                            (0, expected, b""),
                        )
                    else:
                        oracle = subprocess.run(
                            [
                                sys.executable,
                                "-c",
                                "from clinical_compiler.cli import main; raise SystemExit(main())",
                                "compile",
                                feed,
                                "--policy-seed",
                                *args,
                            ],
                            capture_output=True,
                            check=False,
                            timeout=5,
                        )
                        self.assertEqual(oracle.returncode, 2, oracle.stderr)
                        self.assertEqual(
                            oracle.stderr,
                            f"UNRESOLVED_POLICY: {result.detail}\n".encode(),
                        )
                        self.assertEqual(
                            (actual.returncode, actual.stdout, actual.stderr),
                            (2, b"", oracle.stderr),
                        )


if __name__ == "__main__":
    unittest.main()
