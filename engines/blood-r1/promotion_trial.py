"""CI-only test of future canonical native command name; not an installer.

The official Python entry point remains untouched. A separately authorized
synthetic job can copy the reviewed exact staged ELF inside a temporary
directory, choose that directory only in its child process PATH, exercise
the portable contract, and select the official Python executable explicitly
on a different reviewed invocation. No source, release, or fallback change.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import artifact
from publication_trace import DOCUMENT, ROW, SEED

CANONICAL = "clinical-compiler"
TOP_HELP = (
    "usage: clinical-compiler [-h] {compile} ...\n\n"
    "Deterministic clinical-record compiler (R1).\n\n"
    "positional arguments:\n"
    "  {compile}\n"
    "    compile   Compile INPUT into the R1 document mode.\n\n"
    "options:\n"
    "  -h, --help  show this help message and exit\n"
).encode()


def prepare_trial_command(staged: Path, trial_root: Path) -> Path:
    if not staged.is_absolute() or staged.name != artifact.BINARY:
        raise artifact.ArtifactError("explicit reviewed staged executable required")
    with artifact.private_parent(staged.parent) as fd:
        binary = artifact.read_staged(fd, staged.name, artifact.MAX_BINARY_BYTES, 0o500)
    artifact.verify_elf(binary)
    with artifact.private_parent(trial_root) as fd:
        artifact.write_new(fd, CANONICAL, binary, 0o500)
        try:
            if artifact.read_staged(fd, CANONICAL, artifact.MAX_BINARY_BYTES, 0o500) != binary:
                raise artifact.ArtifactError("trial copy differs from pinned ELF")
            os.fsync(fd)
        except BaseException:
            os.unlink(CANONICAL, dir_fd=fd)
            raise
    return trial_root / CANONICAL


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", required=True, type=Path)
    parser.add_argument("--python-official", required=True, type=Path)
    args = parser.parse_args()
    artifact.verify_sources()
    with tempfile.TemporaryDirectory(prefix="r1-canonical-command-synthetic-") as d:
        root = Path(d)
        bin_dir = root / "bin"
        bin_dir.mkdir(mode=0o700)
        chosen = prepare_trial_command(args.staged, bin_dir)
        assert shutil.which(CANONICAL, path=str(bin_dir)) == str(chosen)
        # PATH is scoped to these synthetic caller processes only, not the
        # repository, user's shell, system PATH, process-wide PATH or default.
        env = {"PATH": str(bin_dir), "HOME": d, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
        helper = subprocess.run([CANONICAL, "--help"], env=env, cwd=root, capture_output=True, check=False, timeout=10)
        assert helper.returncode == 0 and helper.stdout == TOP_HELP and helper.stderr == b""
        src, seed, output = root / "feed.jsonl", root / "explicit-seed.json", root / "distinct-native-result.txt"
        src.write_bytes(ROW)
        seed.write_bytes(SEED)
        actual = subprocess.run(
            [CANONICAL, "compile", str(src), "--policy-seed", str(seed), "--output", str(output)],
            env=env, cwd=root, capture_output=True, check=False, timeout=10,
        )
        assert actual.returncode == 0 and actual.stdout == b"" and actual.stderr == b"" and output.read_bytes() == DOCUMENT
        assert chosen.read_bytes() == args.staged.read_bytes()
        # Existing separate synthetic selection tests, including missing/invalid
        # native cases and manual Python invocation on different destinations.
        # No clinical retry or fallback is implemented here.
        smoke = Path(__file__).resolve().parent / "staging_smoke.py"
        completed = subprocess.run(
            [sys.executable, "-B", str(smoke), "--candidate", str(chosen),
             "--python-official", str(args.python_official)],
            check=False, capture_output=True, timeout=120,
        )
        assert completed.returncode == 0, "explicit engine-selection smoke failed"
        receipt = json.loads(completed.stdout)
        assert receipt["status"] == "PASS_SCOPED_STAGING_NOT_CLINICAL" and len(receipt["cases"]) == 14
        print(json.dumps({"status": "PASS_SCOPED_CANONICAL_NAME_TRIAL_NOT_ACTIVATED",
                          "bare_command_cases": 2, "explicit_selection_cases": receipt["cases"],
                          "binary_sha256": artifact.PROVEN_BINARY_SHA256,
                          "official_default_changed": False, "clinical_approved": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
