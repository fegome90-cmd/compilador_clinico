"""Synthetic runtime receipt and manifest boundary tests (no Blood binary)."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from collect import MAGIC, read_hits
from prepare import shards
from link_probe import overlay_manifest
from probe import ProbeError

FIXTURE = r"""
#include <stdint.h>
extern void __clinical_r1_ir_coverage_hit(uint32_t);
int main(int argc, char **argv) {
    if (argc > 1) __clinical_r1_ir_coverage_hit(5);
    __clinical_r1_ir_coverage_hit(0);
    __clinical_r1_ir_coverage_hit(3);
    __clinical_r1_ir_coverage_hit(3);
    return 9;
}
"""

class ReceiptTests(unittest.TestCase):
    def test_real_c_callback_and_fail_closed_receipt(self):
        cc = Path(os.environ["R1_COV_TEST_CC"])
        self.assertTrue(cc.is_absolute() and cc.is_file())
        with tempfile.TemporaryDirectory(prefix="r1-cov-counter-fixture-") as d:
            root = Path(d)
            source, exe = root / "fixture.c", root / "fixture"
            source.write_text(FIXTURE)
            build = subprocess.run([str(cc), "-DR1COV_EDGES=5", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                    "-Wno-unused-parameter", str(Path(__file__).parent / "counter.c"), str(source), "-o", str(exe)],
                                   capture_output=True, timeout=30, check=False)
            self.assertEqual(build.returncode, 0, build.stderr.decode())
            target = root / "hits"
            env = {"PATH": os.defpath, "R1COV_COUNTER_PATH": str(target)}
            good = subprocess.run([str(exe)], env=env, capture_output=True, timeout=5, check=False)
            self.assertEqual((good.returncode, good.stdout, good.stderr), (9, b"", b""))
            raw = target.read_bytes()
            self.assertEqual(raw, MAGIC + bytes([1,0,0,1,0]))
            self.assertEqual(read_hits(target, 5), {0,3})
            repeated = subprocess.run([str(exe)], env=env, capture_output=True, timeout=5, check=False)
            self.assertEqual(repeated.returncode, 125)
            self.assertEqual(target.read_bytes(), raw)
            missing = subprocess.run([str(exe)], env={"PATH": os.defpath}, capture_output=True, timeout=5, check=False)
            self.assertEqual(missing.returncode, 125)
            invalid_path = root / "invalid"
            invalid = subprocess.run([str(exe), "bad-id"], env={**env, "R1COV_COUNTER_PATH": str(invalid_path)},
                                     capture_output=True, timeout=5, check=False)
            self.assertEqual(invalid.returncode, 125)
            # Collector refuses any failed measurement even if a partial file exists.

    def test_overlay_only_changes_exact_shard_rows(self):
        raw = 'cc-path: clang\n0000-a.ll 12 ab\nnative-cflags: -O0\nnative-src: native/fixture.c 1 ab\n'
        result = overlay_manifest(raw, {'0000-a.ll': b'abc'}, b'c')
        self.assertIn('cc-path: clang\nnative-cflags:', result.replace(result.splitlines()[1]+'\n',''))
        self.assertEqual(shards(result), {'0000-a.ll':3,'9999-r1-coverage-counter.ll':1})
        self.assertIn('native-src: native/fixture.c 1 ab\n', result)
        with self.assertRaises(ProbeError):
            overlay_manifest(raw, {'0001-other.ll': b'abc'}, b'c')

    def test_invalid_receipts_and_manifest_inventory(self):
        self.assertEqual(shards("cc-path: clang\n0000-a.ll 12 ab\n0001-b.ll 25 cd\n"), {"0000-a.ll": 12,"0001-b.ll": 25})
        for raw in ("cc-path: clang\n", "0000-a.ll 0 ff\n", "0000-a.ll 12 ab\n0000-a.ll 12 ab\n"):
            with self.assertRaises(ProbeError):
                shards(raw)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "hits"
            for raw in (MAGIC + b"\x01", MAGIC + bytes([0,0,2,0,0]), b"WRONGHDR" + bytes(5)):
                p.write_bytes(raw)
                p.chmod(0o600)
                with self.assertRaises(ProbeError):
                    read_hits(p, 5)
            p.write_bytes(MAGIC + bytes(5))
            p.chmod(0o644)
            with self.assertRaises(ProbeError):
                read_hits(p, 5)

if __name__ == "__main__":
    unittest.main(verbosity=2)
