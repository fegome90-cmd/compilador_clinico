"""Rebuild an isolated *test-only* instrumented ELF using Blood's IR export.

Never runs the resulting ELF. Uses the pinned compiler-generated bootstrap
from a fresh controlled export; never accepts externally supplied scripts.
Only a separately authorized synthetic CI job may call this tool.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

from prepare import shards, ENGINE, SHARD
import artifact
from probe import require, ProbeError, MAX_IR_BYTES, MAX_EDGES
from receipts import job_context, inventory, verify_bootstrap, canonical, link_record, SOURCE_MANIFEST, SOURCE_COMMIT, export_files

MAX_EXPORT_BYTES = 512 * 1024 * 1024
COUNTER = "9999-r1-coverage-counter.ll"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def overlay_manifest(raw: str, replacements: dict[str, bytes], counter: bytes) -> str:
    """This is a measurement overlay, not an original Blood export manifest."""
    require(set(shards(raw)) == set(replacements) and COUNTER not in replacements, "overlay shard inventory differs")
    rows = []
    for line in raw.splitlines():
        match = SHARD.fullmatch(line)
        if match:
            name = match.group(1)
            data = replacements[name]
            rows.append(f"{name} {len(data)} {sha(data)}")
        else:
            rows.append(line)
    rows.append(f"{COUNTER} {len(counter)} {sha(counter)}")
    return "\n".join(rows) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ir", type=Path, required=True)
    p.add_argument("--instrumented-shards", type=Path, required=True)
    p.add_argument("--expected-inventory-sha256", required=True, help="trusted current-job prepare step output")
    p.add_argument("--work-dir", type=Path, required=True)
    p.add_argument("--clang", type=Path, required=True)
    opts = p.parse_args()
    job = job_context()
    artifact.verify_sources()
    require(artifact.SOURCE_MANIFEST_SHA256 == SOURCE_MANIFEST and artifact.SOURCE_HEAD == SOURCE_COMMIT, "source pin differs")
    for path in (opts.ir, opts.instrumented_shards):
        require(path.is_absolute() and path.resolve(strict=True) == path and path.is_dir(), "input directory not canonical")
    require(opts.work_dir.is_absolute() and opts.work_dir.parent.resolve(strict=True) == opts.work_dir.parent,
            "fresh work directory needs canonical parent")
    require(opts.clang.is_absolute() and opts.clang.is_file() and os.access(opts.clang, os.X_OK), "explicit Clang required")
    raw_inventory = artifact.read_regular(opts.instrumented_shards / "inventory.json", 32 * 1024 * 1024, "edge inventory")
    inv = inventory(raw_inventory, opts.expected_inventory_sha256, job)
    n = inv["denominator"]
    require(type(n) is int and 0 < n <= MAX_EDGES, "empty/invalid edge inventory")
    require(inv["source_manifest_sha256"] == artifact.SOURCE_MANIFEST_SHA256 and inv["reviewed_source_commit"] == artifact.SOURCE_HEAD,
            "inventory source pin differs")
    require(inv["source_coverage_gate"] == "BLOCKED_UNVERIFIED_SOURCE_MAPPING", "invalid source certification")
    raw = artifact.read_regular(opts.ir / "MANIFEST.txt", 2 * 1024 * 1024, "export manifest")
    script = artifact.read_regular(opts.ir / "bootstrap.sh", 128 * 1024, "export bootstrap")
    verify_bootstrap(script)
    require(sha(raw) == inv["upstream_manifest_sha256"] and sha(script) == inv["upstream_bootstrap_sha256"], "upstream export changed")
    require(export_files(opts.ir) == inv["export_files"], "complete compiler export changed")
    expected = shards(raw.decode("utf-8"))
    records = {r["path"]:r for r in inv["shard_receipts"]}
    require(len(records) == len(inv["shard_receipts"]) and set(records) == set(expected),
            "missing/duplicate shard receipt")
    replacements = {}
    replacement_bytes = 0
    for name, record in records.items():
        old = artifact.read_regular(opts.ir / name, MAX_IR_BYTES, "original shard")
        new = artifact.read_regular(opts.instrumented_shards / name, MAX_IR_BYTES * 2, "instrumented shard")
        require(len(old) == expected[name] == record["base_bytes"] and sha(old) == record["base_sha256"],
                "original IR changed")
        require(len(new) == record["instrumented_bytes"] and sha(new) == record["instrumented_sha256"],
                "instrumented IR changed")
        replacement_bytes += len(new)
        require(replacement_bytes <= MAX_EXPORT_BYTES, "instrumented overlay exceeds total byte bound")
        replacements[name] = new
    # Fresh export only: reject symlinks, special files, prebuilt object/output,
    # or a directory that would copy outside the approved synthetic work area.
    entries = list(opts.ir.rglob("*"))
    size = 0
    for child in entries:
        mode = child.lstat().st_mode
        require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), "nonregular export entry")
        require(".obj" not in child.relative_to(opts.ir).parts and child.name not in {"blood0", COUNTER}, "export is not fresh")
        if stat.S_ISREG(mode):
            size += child.stat().st_size
            require(size <= MAX_EXPORT_BYTES, "export exceeds total byte bound")
    opts.work_dir.mkdir(mode=0o700)
    for child in entries:
        dest = opts.work_dir / child.relative_to(opts.ir)
        if child.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(child, dest)
    for name, data in replacements.items():
        (opts.work_dir / name).write_bytes(data)
    env = {"PATH": os.defpath, "HOME": str(opts.work_dir), "CC": str(opts.clang),
           "JOBS": "2", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    version = subprocess.run([str(opts.clang), "--version"], env=env, capture_output=True, timeout=10, check=True).stdout.decode()
    require(re.search(r"clang version " + str(inv["llvm_version"][0]) + r"\.", version) is not None,
            "Clang major and LLVM C API major differ")
    counter_path = opts.work_dir / COUNTER
    counter_source = Path(__file__).resolve().parent / "counter.c"
    counter_source_bytes = artifact.read_regular(counter_source, 64 * 1024, "measurement counter source")
    subprocess.run([str(opts.clang), "-std=c11", "-O0", "-fPIC", f"-DR1COV_EDGES={n}",
                    "-S", "-emit-llvm", str(counter_source), "-o", str(counter_path)],
                   env=env, cwd=opts.work_dir, timeout=60, check=True)
    counter = artifact.read_regular(counter_path, 2 * 1024 * 1024, "counter IR")
    (opts.work_dir / "ORIGINAL_MANIFEST.txt").write_bytes(raw)
    (opts.work_dir / "MANIFEST.txt").write_text(overlay_manifest(raw.decode(), replacements, counter), encoding="utf-8")
    copied = artifact.read_regular(opts.work_dir / "bootstrap.sh", 128 * 1024, "bootstrap copy")
    verify_bootstrap(copied)
    require(sha(copied) == inv["upstream_bootstrap_sha256"], "bootstrap copy changed")
    subprocess.run(["/bin/sh", str(opts.work_dir / "bootstrap.sh")], env=env, cwd=opts.work_dir,
                   timeout=600, check=True)
    binary = opts.work_dir / "blood0"
    data = artifact.read_regular(binary, artifact.MAX_BINARY_BYTES, "instrumented ELF")
    require(data[:7] == b"\x7fELF\x02\x01\x01" and sha(data) != artifact.PROVEN_BINARY_SHA256,
            "expected distinct test-only ELF")
    require(artifact.read_regular(counter_source,64*1024,"measurement counter source") == counter_source_bytes, "counter source changed")
    receipt_bytes = canonical(link_record(raw_inventory, inv, data, counter_source_bytes, job))
    receipt_path = opts.work_dir / "link-receipt.json"
    with receipt_path.open("xb") as receipt:
        receipt.write(receipt_bytes)
    print(json.dumps({"status": "TEST_ONLY_INSTRUMENTED_ELF_BUILT_NOT_EXECUTED",
                      "path": str(binary), "sha256": sha(data), "inventory_edges": n,
                      "link_receipt_path": str(receipt_path), "link_receipt_sha256": sha(receipt_bytes)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ProbeError, artifact.ArtifactError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print("COVERAGE_LINK_BLOCKED:", type(exc).__name__, str(exc), file=sys.stderr)
        raise SystemExit(2)
