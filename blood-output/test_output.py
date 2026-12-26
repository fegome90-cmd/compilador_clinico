"""Linux + strace + Blood 0.0.23: uv run --no-sync python blood-output/test_output.py"""

import os
import re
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


# strace -y supplies descriptor paths; -xx makes path bytes unambiguous,
# including the non-ASCII parent.
HEX_PATH = r"(?:\\x[0-9a-fA-F]{2})+"
FD_PATH = rf"\d+<({HEX_PATH})>"
RESULT_FD = re.compile(rf" = {FD_PATH}$")
RENAME = re.compile(
    rf'^rename\("({HEX_PATH})", "({HEX_PATH})"\)\s+= (.*)$'
    rf'|^renameat\(AT_FDCWD(?:<({HEX_PATH})>)?, "({HEX_PATH})", '
    rf'AT_FDCWD(?:<({HEX_PATH})>)?, "({HEX_PATH})"\)\s+= (.*)$'
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def decode_path(encoded: str, root: Path) -> Path:
    return root / os.fsdecode(bytes.fromhex(encoded.replace(r"\x", "")))


def decode_renameat_path(encoded: str, cwd: str | None, root: Path) -> Path:
    path = decode_path(encoded, Path())
    if path.is_absolute():
        return path  # The kernel ignores dirfd for absolute path operands.
    require(
        cwd is not None and decode_path(cwd, Path()) == root,
        "relative renameat operand lacks the expected cwd annotation",
    )
    return root / path


def assert_fault_target(
    trace: str, inject: str, root: Path, dest: Path, stage: str
) -> None:
    """Assert actual descriptor/path and publication boundary, not injection ordinal."""
    rows = [row.rstrip() for row in trace.splitlines()]
    operation, fault, _ = inject.split(":")
    errno = fault.removeprefix("error=")
    injected = [(i, row) for i, row in enumerate(rows) if row.endswith(" (INJECTED)")]
    require(len(injected) == 1, "expected exactly one injected syscall")
    index, line = injected[0]
    require(
        bool(
            re.fullmatch(
                rf"{operation}\(.*\)\s+= -1 {errno}(?: \([^)]*\))? \(INJECTED\)", line
            )
        ),
        "wrong injected operation or errno",
    )

    # Identify the staging file through its exclusive open, not its random nonce.
    staged = []
    for row in rows[:index]:
        if not row.startswith(("open(", "openat(", "openat2(")):
            continue
        found = RESULT_FD.search(row)
        if found and re.search(r"\bO_CREAT\b", row) and re.search(r"\bO_EXCL\b", row):
            path = decode_path(found[1], root)
            if path.parent == dest.parent and path != dest:
                staged.append(path)
    require(len(staged) == 1, "expected one exclusive staging file in destination parent")
    temp = staged[0]

    renames = []
    for i, row in enumerate(rows):
        if not row.startswith(("rename(", "renameat(", "renameat2(")):
            continue
        found = RENAME.fullmatch(row)
        if found is None:
            raise AssertionError("unsupported or undecoded rename trace")
        if found[1]:
            source, target, result = found.group(1, 2, 3)
            actual_paths = (decode_path(source, root), decode_path(target, root))
        else:
            source_cwd, source, target_cwd, target, result = found.group(4, 5, 6, 7, 8)
            actual_paths = (
                decode_renameat_path(source, source_cwd, root),
                decode_renameat_path(target, target_cwd, root),
            )
        require(actual_paths == (temp, dest), "rename did not move staging file to destination")
        require(
            any(
                (m := re.fullmatch(rf"fsync\({FD_PATH}\)\s+= 0", earlier))
                and decode_path(m[1], root) == temp
                for earlier in rows[:i]
            ),
            "staging file was not synced before rename attempt",
        )
        renames.append((i, result))

    if stage in ("Io", "Sync", "SyncDir"):
        fd = re.match(rf"{operation}\({FD_PATH}(?=[,)])", line)
        if fd is None:
            raise AssertionError("missing injected descriptor path")
        expected = dest.parent if stage == "SyncDir" else temp
        require(decode_path(fd[1], root) == expected, "injection hit the wrong path")
    else:
        require(stage == "Rename", "unexpected failure stage")
        require(len(renames) == 1 and renames[0][0] == index, "wrong rename injection")

    if stage == "SyncDir":
        require(
            len(renames) == 1 and renames[0][1] == "0" and renames[0][0] < index,
            "parent sync failure did not follow successful replacement",
        )
    elif stage == "Rename":
        require(renames[0][1].endswith(" (INJECTED)"), "rename did not fail as injected")
    else:
        require(not renames, "rename attempted despite pre-replacement failure")


def assert_probe_stage(stderr: bytes, expected: str) -> bytes:
    stage, separator, error = stderr.partition(b"\n")
    require(
        bool(separator) and stage == expected.encode("ascii") and bool(error),
        "wrong or missing typed Blood failure stage",
    )
    return error



class TraceContractTests(unittest.TestCase):
    """Synthetic trace controls; native fault injection runs in OutputTests."""

    def test_fault_target_contract(self) -> None:
        root = Path("/tmp/atomic-fixture")
        dest = root / "salida clínica" / "documento"
        temp = dest.with_name(".documento.synthetic.tmp")

        def hx(path: Path) -> str:
            return "".join(f"\\x{byte:02x}" for byte in os.fsencode(path))

        stage_fd = f"5<{hx(temp)}>"
        parent_fd = f"5<{hx(dest.parent)}>"
        stage_open = (
            f'openat(AT_FDCWD, "{hx(temp)}", O_WRONLY|O_CREAT|O_EXCL, 0600) = {stage_fd}'
        )
        file_sync = f"fsync({stage_fd}) = 0"
        rename = f'rename("{hx(temp)}", "{hx(dest.relative_to(root))}") = 0'
        rename_at = (
            f'renameat(AT_FDCWD<{hx(root)}>, "{hx(temp.relative_to(root))}", '
            f'AT_FDCWD<{hx(root)}>, "{hx(dest.relative_to(root))}") = 0'
        )
        foreign_cwd = Path("/tmp/foreign-cwd")
        rename_at_foreign_source = rename_at.replace(
            f"AT_FDCWD<{hx(root)}>", f"AT_FDCWD<{hx(foreign_cwd)}>", 1
        )
        rename_at_foreign_target = rename_at.replace(
            f', AT_FDCWD<{hx(root)}>', f', AT_FDCWD<{hx(foreign_cwd)}>', 1
        )
        rename_at_absolute = (
            f'renameat(AT_FDCWD<{hx(foreign_cwd)}>, "{hx(temp)}", '
            f'AT_FDCWD, "{hx(dest)}") = 0'
        )
        eio = " = -1 EIO (Input/output error) (INJECTED)"
        enospc = " = -1 ENOSPC (No space left on device) (INJECTED)"
        pre_sync = f"fsync({stage_fd})" + eio
        post_sync = f"fsync({parent_fd})" + eio
        write = f'write({stage_fd}, "\\x61", 1)' + enospc
        cases = (
            ("write:error=ENOSPC:when=1", "Io", [stage_open, write]),
            ("fsync:error=EIO:when=1", "Sync", [stage_open, pre_sync]),
            ("rename:error=EIO:when=1", "Rename", [stage_open, file_sync, rename[:-4] + eio]),
            ("renameat:error=EIO:when=1", "Rename", [stage_open, file_sync, rename_at[:-4] + eio]),
            ("fsync:error=EIO:when=2", "SyncDir", [stage_open, file_sync, rename, post_sync]),
            ("fsync:error=EIO:when=2", "SyncDir", [stage_open, file_sync, rename_at, post_sync]),
            ("fsync:error=EIO:when=2", "SyncDir", [stage_open, file_sync, rename_at_absolute, post_sync]),
        )
        for inject, stage, lines in cases:
            with self.subTest(inject=inject, stage=stage, lines=lines):
                assert_fault_target("\n".join(lines), inject, root, dest, stage)

        before = "fsync:error=EIO:when=1"
        after = "fsync:error=EIO:when=2"
        wrong = (
            (before, "Sync", [stage_open, post_sync]),  # same fd and errno, wrong object
            (before, "Sync", [stage_open, f"fsync(5<{hx(dest)}>)" + eio]),
            (before, "Sync", [stage_open, "fsync(5)" + eio]),
            (before, "Sync", [stage_open.replace("O_EXCL", "O_TRUNC"), pre_sync]),
            (before, "Sync", [stage_open, pre_sync, pre_sync]),
            (before, "Sync", [stage_open, pre_sync.replace("EIO", "EPERM")]),
            (before, "Sync", [stage_open, pre_sync, rename]),
            (after, "SyncDir", [stage_open, file_sync, rename, pre_sync]),
            (after, "SyncDir", [stage_open, file_sync, post_sync, rename]),
            (after, "SyncDir", [stage_open, rename, post_sync]),
            (after, "SyncDir", [stage_open, file_sync, rename.replace(hx(dest.relative_to(root)), hx(Path("elsewhere"))), post_sync]),
            ("rename:error=EIO:when=1", "Rename", [stage_open, file_sync, rename.replace(hx(temp), hx(dest))[:-4] + eio]),
            ("write:error=ENOSPC:when=1", "Io", [stage_open, write.replace(stage_fd, parent_fd)]),
            (after, "SyncDir", [stage_open, file_sync, rename_at_foreign_source, post_sync]),
            (after, "SyncDir", [stage_open, file_sync, rename_at_foreign_target, post_sync]),
            ("renameat:error=EIO:when=1", "Rename", [stage_open, file_sync, rename_at_foreign_target[:-4] + eio]),
            ("rename:error=EIO:when=1", "Rename", [stage_open, rename[:-4] + eio]),
            (after, "SyncDir", [stage_open, file_sync, rename_at.replace(f"AT_FDCWD<{hx(root)}>", "AT_FDCWD", 1), post_sync]),
        )
        for inject, stage, lines in wrong:
            with self.subTest(inject=inject, stage=stage, lines=lines):
                with self.assertRaises(AssertionError):
                    assert_fault_target("\n".join(lines), inject, root, dest, stage)

    def test_probe_stage_contract(self) -> None:
        errno = b"Input/output error\n"
        for stage in ("Sync", "Close", "Rename", "SyncDir"):
            self.assertEqual(assert_probe_stage(stage.encode() + b"\n" + errno, stage), errno)
        for data, expected in (
            (errno, "Sync"),
            (b"SyncDir\n" + errno, "Sync"),
            (b"Sync\n" + errno, "SyncDir"),
            (b"Sync\n", "Sync"),
        ):
            with self.subTest(data=data, expected=expected):
                with self.assertRaises(AssertionError):
                    assert_probe_stage(data, expected)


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
        stage: str = "Io",
        document: bytes = DOCUMENT,
    ) -> None:
        expected_error = None
        print(f"parity: {initial}, {len(document)} bytes, {failure or 'no injection'}")
        for engine in ("python", "blood"):
            with self.subTest(engine=engine), TemporaryDirectory() as work:
                root = Path(work).resolve()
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
                        "-y",
                        "-xx",
                        "-e",
                        "trace=open,openat,openat2,write,fsync,rename,renameat,renameat2",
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
                    assert_fault_target(
                        trace.read_text(encoding="ascii"), inject, root, dest, stage
                    )
                    trace.unlink()
                success = published and not failure
                self.assertEqual(result.returncode, 0 if success else 70, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(bool(result.stderr), not success)
                if engine == "python":
                    expected_error = result.stderr
                else:
                    if success:
                        self.assertEqual(result.stderr, expected_error)
                    else:
                        self.assertEqual(
                            assert_probe_stage(result.stderr, stage), expected_error
                        )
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
        self.compare("directory", False, stage="Rename")

    def test_failure_before_rename(self) -> None:
        for failure, stage in (
            ("write:error=ENOSPC:when=1", "Io"),
            ("fsync:error=EIO:when=1", "Sync"),
            ("rename:error=EIO:when=1", "Rename"),
        ):
            for initial in ("existing", "absent"):
                with self.subTest(failure=failure, initial=initial):
                    self.compare(initial, False, failure=failure, stage=stage)

    def test_directory_sync_failure_after_rename(self) -> None:
        self.compare("existing", True, failure="fsync:error=EIO:when=2", stage="SyncDir")


if __name__ == "__main__":
    unittest.main()
