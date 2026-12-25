"""Linux + strace + Blood 0.0.23: uv run --no-sync python blood-output/test_output.py"""

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
GOLD = HERE.parent / "tests/golden/scenarios"
DOCUMENT = (GOLD / "standard_mixed.document.txt").read_bytes()

# Expose only the OS error text, not the CLI's paths or temporary nonce.
REFERENCE = """
import sys
from pathlib import Path
from clinical_compiler.cli import _atomic_write

try:
    _atomic_write(sys.stdin.buffer.read(), Path(sys.argv[1]))
except OSError as error:
    print(error.strerror, file=sys.stderr)
    sys.exit(70)
"""


class OutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        build = TemporaryDirectory()
        cls.addClassCleanup(build.cleanup)
        cls.probe = Path(build.name) / "probe"
        subprocess.run(["blood", "build", "-o", cls.probe], cwd=HERE, check=True)

    def compare(
        self,
        initial: str,
        published: bool,
        *,
        failure: str = "",
        document: bytes = DOCUMENT,
    ) -> None:
        expected_error = None
        print(f"parity: {initial}, {len(document)} bytes, {failure or 'no injection'}")
        for engine in ("python", "blood"):
            with self.subTest(engine=engine), TemporaryDirectory() as work:
                root = Path(work)
                parent = root / "salida clínica"
                dest = parent / "documento"
                if initial != "missing parent":
                    parent.mkdir()
                if initial == "existing":
                    dest.write_bytes(b"old")
                    dest.chmod(0o644)
                    (root / "original").hardlink_to(dest)
                elif initial == "directory":
                    dest.mkdir()
                elif initial == "symlink":
                    (root / "original").write_bytes(b"old")
                    dest.symlink_to("../original")

                before = set(root.rglob("*"))
                command = (
                    [sys.executable, "-B", "-c", REFERENCE]
                    if engine == "python"
                    else [str(self.probe)]
                )
                if failure:
                    inject = failure
                    if engine == "blood":
                        inject = inject.replace("rename:", "renameat:")
                    command = [
                        "strace",
                        "-o",
                        "trace",
                        "-e",
                        f"inject={inject}",
                        *command,
                    ]
                result = subprocess.run(
                    [*command, dest.relative_to(root)],
                    cwd=root,
                    input=document,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                if failure:
                    trace = root / "trace"
                    self.assertIn(b"INJECTED", trace.read_bytes())
                    trace.unlink()
                success = published and not failure
                self.assertEqual(result.returncode, 0 if success else 70, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(bool(result.stderr), not success)
                if engine == "python":
                    expected_error = result.stderr
                else:
                    self.assertEqual(result.stderr, expected_error)
                self.assertEqual(
                    set(root.rglob("*")), before | ({dest} if published else set())
                )
                if published:
                    self.assertFalse(dest.is_symlink())
                    self.assertEqual(dest.read_bytes(), document)
                    self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
                elif initial == "existing":
                    self.assertEqual(dest.read_bytes(), b"old")
                    self.assertEqual(dest.stat().st_mode & 0o777, 0o644)
                elif initial == "directory":
                    self.assertTrue(dest.is_dir())
                if initial in ("symlink", "existing"):
                    self.assertEqual((root / "original").read_bytes(), b"old")

    def test_document_bytes(self) -> None:
        for path in GOLD.glob("*.document.txt"):
            with self.subTest(document=path.name):
                self.compare("absent", True, document=path.read_bytes())
        self.compare("existing", True, document="presión\n".encode() * 10000)
        self.compare("symlink", True)

    def test_invalid_destinations(self) -> None:
        self.compare("missing parent", False)
        self.compare("directory", False)

    def test_failure_before_rename(self) -> None:
        for failure in (
            "write:error=ENOSPC:when=1",
            "fsync:error=EIO:when=1",
            "rename:error=EIO:when=1",
        ):
            for initial in ("existing", "absent"):
                with self.subTest(failure=failure, initial=initial):
                    self.compare(initial, False, failure=failure)

    def test_directory_sync_failure_after_rename(self) -> None:
        self.compare("existing", True, failure="fsync:error=EIO:when=2")


if __name__ == "__main__":
    unittest.main()
