"""Prepare test-only instrumented IR shards and an exact inventory.

Use the pinned Blood plain bootstrap IR export with --symbols. Blood 0.0.23
rejects --opt and --lto on this route; do not claim unoptimized IR.
Runs only the exact pinned compiler's IR export in a fresh controlled CI
folder. It never links, installs or executes a clinical binary.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import os
import sys

from probe import LLVM, Scope, Instrument, require, ProbeError, MAX_IR_BYTES
from receipts import SOURCE_FILES, TOOLCHAIN, SOURCE_MANIFEST, SOURCE_COMMIT, EXPORT_ARGS, job_context, export_record, verify_bootstrap, check_digest, inventory, export_files

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE))
import artifact  # noqa: E402

SHARD = re.compile(r"([0-9]{4}-[^ /\\]+\.ll) ([0-9]+) ([0-9a-fA-F]+)")
SOURCE_ROOT = ENGINE / "native-r1-candidate"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def shards(manifest: str) -> dict[str, int]:
    result = {}
    for line in manifest.splitlines():
        match = SHARD.fullmatch(line)
        if not match:
            require(not re.match(r"[0-9]{4}-", line), "malformed LLVM shard receipt")
            continue
        name, size, _upstream_hash = match.groups()
        require(name not in result and 0 < int(size) <= MAX_IR_BYTES, "invalid or duplicate shard receipt")
        result[name] = int(size)
    require(bool(result), "no LLVM shards in upstream manifest")
    return result


def prepare(llvm: LLVM, ir: Path, output: Path, provenance: dict) -> dict:
    artifact.verify_sources()
    require(ir.is_absolute() and ir.resolve(strict=True) == ir and ir.is_dir(), "expected absolute canonical input directory")
    require(output.is_absolute() and output.parent.resolve(strict=True) == output.parent, "expected canonical output parent")
    original = artifact.read_regular(ir / "MANIFEST.txt", 2 * 1024 * 1024, "emitted manifest")
    expected = shards(original.decode("utf-8"))
    bootstrap = artifact.read_regular(ir / "bootstrap.sh", 128 * 1024, "upstream LLVM bootstrap")
    verify_bootstrap(bootstrap)
    require(set(expected) == {p.name for p in ir.glob("*.ll")}, "actual LLVM shard inventory differs")
    require({p.name for p in SOURCE_ROOT.glob("*.blood")} == SOURCE_FILES | {"boundary_tests.blood", "package.blood"}, "source scope changed; review before proceeding")
    meter = Instrument(llvm, Scope(SOURCE_ROOT, SOURCE_FILES))
    output.mkdir(mode=0o700)  # refuse overwrite, never modify export
    records = []
    for name in sorted(expected):
        path = ir / name
        raw = artifact.read_regular(path, MAX_IR_BYTES, "emitted IR shard")
        require(len(raw) == expected[name], "emitted shard byte length differs")
        ctx = llvm.ContextCreate()
        module = None
        try:
            module = llvm.parse(ctx, raw, name)
            meter.apply(ctx, module, name)
            changed = llvm.serialize(module)
            require(len(changed) <= MAX_IR_BYTES * 2, "instrumented shard exceeds bound")
        finally:
            if module:
                llvm.DisposeModule(module)
            llvm.ContextDispose(ctx)
        with (output / name).open("xb") as dest:
            dest.write(changed)
        records.append({"path": name, "base_bytes": len(raw), "base_sha256": digest(raw),
                        "instrumented_bytes": len(changed), "instrumented_sha256": digest(changed)})
    inventory = {
        **meter.report(set()),
        "source_manifest_sha256": artifact.SOURCE_MANIFEST_SHA256,
        "reviewed_source_commit": artifact.SOURCE_HEAD,
        "source_paths": sorted(SOURCE_FILES),
        "excluded_paths": {"boundary_tests.blood": "test-only", "package.blood": "package declaration"},
        "upstream_manifest_sha256": digest(original),
        "upstream_bootstrap_sha256": digest(bootstrap),
        "export_provenance": provenance,
        "export_files": export_files(ir),
        "shard_receipts": records,
    }
    with (output / "inventory.json").open("x", encoding="utf-8") as stream:
        json.dump(inventory, stream, sort_keys=True, indent=2)
        stream.write("\n")
    require(inventory["denominator"] > 0, "no attributed app outcomes; source mapping blocked")
    raw_inventory = (output / "inventory.json").read_bytes()
    return {"status": "IR_INVENTORY_PREPARED_NOT_EXECUTED", "denominator": inventory["denominator"],
            "unknown": len(inventory["unattributed_sites"]), "missing_files": inventory["not_observed_source_files"],
            "inventory_path": str(output / "inventory.json"), "inventory_sha256": digest(raw_inventory)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llvm-library", type=Path, required=True)
    parser.add_argument("--llvm-major", type=int, required=True)
    parser.add_argument("--ir", type=Path, required=True, help="fresh nonexisting compiler export directory")
    parser.add_argument("--blood", type=Path, required=True, help="pinned verified compiler executable from official archive")
    parser.add_argument("--expected-blood-sha256", required=True, help="digest from the trusted verified archive extraction step")
    parser.add_argument("--clang", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        job = job_context()
        artifact.verify_sources()
        require(artifact.BLOOD_TOOLCHAIN_SHA256 == TOOLCHAIN and artifact.SOURCE_MANIFEST_SHA256 == SOURCE_MANIFEST and
                artifact.SOURCE_HEAD == SOURCE_COMMIT, "coverage source/toolchain pin differs")
        require(args.ir.is_absolute() and args.ir.parent.resolve(strict=True) == args.ir.parent and
                not args.ir.exists() and not args.ir.is_symlink(), "fresh compiler export directory required")
        require(args.output.is_absolute() and args.output.parent.resolve(strict=True) == args.output.parent and
                not args.output.exists() and not args.output.is_symlink(), "fresh instrumented directory required")
        require(args.clang.is_absolute() and args.clang.is_file() and os.access(args.clang, os.X_OK), "explicit Clang required")
        compiler = artifact.read_regular(args.blood, 256 * 1024 * 1024, "verified Blood compiler")
        check_digest(compiler, args.expected_blood_sha256, "trusted compiler extraction")
        require(os.access(args.blood, os.X_OK), "Blood compiler not executable")
        llvm = LLVM(args.llvm_library, args.llvm_major)
        # The fresh path is produced in this command, not supplied by an operator
        # as arbitrary IR or a script. CI must independently pin the official
        # archive/extraction, approved code/head and trusted job context.
        args.ir.mkdir(mode=0o700)
        env = {"PATH":os.defpath, "HOME":str(args.ir.parent), "BLOOD_CC":str(args.clang),
               "LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
        version = subprocess.run([str(args.blood), "--version"], env=env, cwd=SOURCE_ROOT, timeout=15,
                                 capture_output=True, check=True).stdout.decode("utf-8")
        require(re.search(r"(?<![0-9.])0\.0\.23(?![0-9.])",version) is not None, "Blood toolchain version differs")
        subprocess.run([str(args.blood), *EXPORT_ARGS, "-o", str(args.ir)], env=env, cwd=SOURCE_ROOT,
                       timeout=600, check=True)
        provenance = export_record(job, digest(compiler))
        result = prepare(llvm, args.ir, args.output, provenance)
        raw_inventory = Path(result["inventory_path"]).read_bytes()
        inventory(raw_inventory, result["inventory_sha256"], job)
    except (ProbeError, artifact.ArtifactError, OSError, UnicodeError, subprocess.SubprocessError) as exc:
        print("COVERAGE_PROBE_BLOCKED:", type(exc).__name__, str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
