#!/usr/bin/env python3
"""Synthetic integration CI only; explicit independent engine invocations.

This is not a dispatcher or clinical entry point. It never installs, downloads,
retries a failed compile, selects an engine, or processes user data.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import artifact
from publication_trace import DOCUMENT, DUP, PRIOR, ROW, SEED


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--python-official", type=Path, required=True)
    opts = parser.parse_args()
    native, python = opts.candidate, opts.python_official
    assert native.is_absolute() and python.is_absolute()
    assert native.resolve(strict=True) == native
    artifact.verify_elf(artifact.read_regular(native, artifact.MAX_BINARY_BYTES, "staged ELF"))
    meta = native.stat()
    assert meta.st_uid == os.getuid() and meta.st_mode & 0o777 == 0o500
    assert python.name == "clinical-compiler" and python.is_file() and os.access(python, os.X_OK)
    assert python != native
    reports: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="blood-r1-staging-synthetic-") as tmp:
        root = Path(tmp)
        env = {
            "PATH": os.defpath,
            "HOME": tmp,
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
        }
        # Independent destinations: manual Python selection is not automatic
        # fallback, a retry, or re-publication of a native request.
        scenarios = [
            ("native-explicit-seed", native, ROW, SEED, 0),
            ("native-no-seed-rejected", native, ROW, None, 2),
            ("native-empty-seed-rejected", native, ROW, b'{"terms":[]}', 2),
            ("native-duplicate-key-rejected", native, DUP, SEED, 3),
            ("explicit-python-historical-deferral", python, ROW, None, 0),
            ("explicit-python-valid-seed", python, ROW, SEED, 0),
        ]
        for label, executable, source, seed, expected in scenarios:
            for prior in (True, False):
                case = root / (label + ("-prior" if prior else "-absent"))
                case.mkdir(mode=0o700)
                source_path = case / "input.jsonl"
                source_path.write_bytes(source)
                target = case / "record.txt"
                args = [str(executable), "compile", str(source_path), "--output", str(target)]
                if seed is not None:
                    seed_path = case / "seed.json"
                    seed_path.write_bytes(seed)
                    args += ["--policy-seed", str(seed_path)]
                if prior:
                    target.write_bytes(PRIOR)
                before = {p.name for p in case.iterdir()}
                result = subprocess.run(args, env=env, cwd=case, capture_output=True, timeout=10, check=False)
                assert result.returncode == expected, (label, result.returncode)
                assert result.stdout == b"", label
                if expected == 0:
                    assert result.stderr == b"" and target.read_bytes() == DOCUMENT, label
                else:
                    assert result.stderr and (target.read_bytes() == PRIOR if prior else not target.exists()), label
                assert {p.name for p in case.iterdir()} == (before | ({"record.txt"} if expected == 0 else set())), label
                reports.append({"case": label, "prior": prior, "exit": expected, "published": expected == 0})
        for prior in (True, False):
            case = root / ("missing-native-prior" if prior else "missing-native-absent")
            case.mkdir(mode=0o700)
            source, seed, target = case / "input.jsonl", case / "seed.json", case / "record.txt"
            source.write_bytes(ROW)
            seed.write_bytes(SEED)
            if prior:
                target.write_bytes(PRIOR)
            before = {p.name for p in case.iterdir()}
            try:
                subprocess.run(
                    [str(case / artifact.BINARY), "compile", str(source), "--policy-seed", str(seed),
                     "--output", str(target)],
                    env=env, cwd=case, capture_output=True, timeout=10, check=False,
                )
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("missing explicit binary unexpectedly launched")
            assert {p.name for p in case.iterdir()} == before
            assert target.read_bytes() == PRIOR if prior else not target.exists()
            reports.append({"case": "missing-native", "prior": prior, "launch": "ENOENT", "published": False})
    assert len(reports) == 14
    print(json.dumps({"status": "PASS_SCOPED_STAGING_NOT_CLINICAL", "cases": reports}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
