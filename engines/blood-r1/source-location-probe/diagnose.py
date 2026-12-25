"""One synthetic metadata calibration. Never certify source coverage."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from collections import Counter

from probe import LLVM, Instrument, Scope, MAX_IR_BYTES, MAX_EDGES, require

SOURCE_SHA = "93bf6c15f2d8c8a5295eb197965185f7cb7249ca3e3b414f285bb12e99e722cf"
PACKAGE_SHA = "0a88816042bc69bd555ce5492bd54ea3ea5de7b268cb1a6401e88a6f322304c9"
GOLDEN_SHA = "f3d63e7977b2816e4e81afea0cc8b16d08ef5140e8da696ba56589be4aa77535"
BOOTSTRAP_SHA = "98f0e1a47e1cb1490a37f6cc77199947510734f1024ec1291f405babf6836f5b"
SHARD = re.compile(r"([0-9]{4}-[^ /\\]+\.ll) ([0-9]+) ([0-9a-fA-F]+)")
COUNTER = "9999-r1-coverage-counter.ll"
MAX_TOTAL = 512 * 1024 * 1024
MAGIC = b"R1COV01\n"
ALL_OUTCOMES = {"A:false", "A:true", "B:false", "B:true"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_regular(path: Path, limit: int) -> bytes:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_size <= limit,
            "nonregular or oversized synthetic input")
    data = path.read_bytes()
    require(len(data) == info.st_size, "input size changed")
    return data


def load_golden(root: Path) -> dict:
    raw = read_regular(root / "main.blood", 65536)
    require(sha(raw) == SOURCE_SHA, "fixture source differs")
    require(sha(read_regular(root / "package.blood", 4096)) == PACKAGE_SHA, "fixture package differs")
    golden = read_regular(root / "known-answer.json", 8192)
    require(sha(golden) == GOLDEN_SHA, "literal known answer differs")
    doc = json.loads(golden)
    lines = raw.decode().splitlines()
    for site in doc["sites"]:
        lo, hi = site["columns"]
        require(lines[site["line"] - 1][lo-1:hi-1] == site["expression"], "source range differs")
    for suite in doc["suites"]:
        hits = {x for i in suite["cases"] for x in doc["cases"][i]["outcomes"]}
        require(len(hits) == suite["hit"] and ALL_OUTCOMES - hits == set(suite["missing"]),
                "literal expected matrix differs")
    return doc


def manifest_files(raw: str) -> dict[str, int]:
    found = {}
    for line in raw.splitlines():
        match = SHARD.fullmatch(line)
        if not match:
            require(not re.match(r"[0-9]{4}-", line), "malformed shard receipt")
            require(not line.startswith("native-src:"), "unexpected fixture native source")
            continue
        name, size, _digest = match.groups()
        require(name not in found and name != COUNTER and 0 < int(size) <= MAX_IR_BYTES,
                "invalid or duplicate shard")
        found[name] = int(size)
    require(bool(found) and sum(found.values()) <= MAX_TOTAL, "no/bounded shard inventory")
    return found


def verify_export(root: Path) -> tuple[bytes, bytes, dict[str, int], dict[str, str]]:
    require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(),
            "noncanonical fresh export")
    raw = read_regular(root / "MANIFEST.txt", 2 * 1024 * 1024)
    script = read_regular(root / "bootstrap.sh", 131072)
    require(sha(script) == BOOTSTRAP_SHA, "compiler-generated bootstrap differs from pin")
    shards = manifest_files(raw.decode())
    require(set(p.name for p in root.iterdir()) == set(shards) | {"MANIFEST.txt", "bootstrap.sh"},
            "unexpected file or native payload in fixture export")
    receipt = {}
    for name, size in shards.items():
        data = read_regular(root / name, MAX_IR_BYTES)
        require(len(data) == size, "IR shard length differs")
        receipt[name] = sha(data)
    return raw, script, shards, receipt


def scan(llvm: LLVM, fixture: Path, ir: Path, destination: Path | None = None) -> dict:
    raw, script, shards, hashes = verify_export(ir)
    meter = Instrument(llvm, Scope(fixture, {"main.blood"}))
    if destination is not None:
        destination.mkdir(mode=0o700)
    total = 0
    for name in sorted(shards):
        data = read_regular(ir / name, MAX_IR_BYTES)
        require(sha(data) == hashes[name], "IR changed before scan")
        ctx = llvm.ContextCreate()
        mod = None
        try:
            mod = llvm.parse(ctx, data, name)
            meter.apply(ctx, mod, name)
            if destination is not None:
                changed = llvm.serialize(mod)
                total += len(changed)
                require(total <= MAX_TOTAL and len(changed) <= 2 * MAX_IR_BYTES, "overlay bound")
                (destination / name).write_bytes(changed)
        finally:
            if mod:
                llvm.DisposeModule(mod)
            llvm.ContextDispose(ctx)
    require(verify_export(ir)[3] == hashes, "fresh compiler export changed")
    return {"manifest_sha256": sha(raw), "bootstrap_sha256": sha(script),
            "shard_sha256": hashes, "edges": [asdict(edge) for edge in meter.edges],
            "unattributed_count": len(meter.unknown),
            "unattributed_app": [u for u in meter.unknown if u["function_file"] == "main.blood" or u["branch_file"] == "main.blood"],
            "unattributed_locations": {f"{key[0]}:{key[1]}": n for key, n in Counter(
                (u["line"], u["column"]) for u in meter.unknown).most_common(8)},
            "external_decision_sites": meter.external_sites, "source_observed": "main.blood" in meter.seen_sources,
            "llvm_version": list(llvm.version)}


def source_candidates(inventory: dict, golden: dict) -> dict[str, int] | None:
    """Only match exact predeclared locations; never infer from symbol or nearby line."""
    result = {}
    branches = set()
    for site in golden["sites"]:
        col = site["columns"][0]
        selected = [e for e in inventory["edges"] if e["branch_file"] == "main.blood"
                    and e["line"] == site["line"] and e["column"] == col]
        if len(selected) != 2 or any(e["kind"] != "br" for e in selected):
            return None
        ids = {(e["shard"], e["function"], e["block"]) for e in selected}
        if len(ids) != 1 or set(e["outcome"] for e in selected) != {"true", "false"} or ids & branches:
            return None
        branches.update(ids)
        for e in selected:
            if type(e["id"]) is not int or not 0 <= e["id"] < len(inventory["edges"]):
                return None
            result[f'{site["id"]}:{e["outcome"]}'] = e["id"]
    if set(result) != ALL_OUTCOMES or len(set(result.values())) != 4:
        return None
    # These four presumed labels are only IR debug-location correlations.
    # They do not establish source semantic identity or prove polarity.
    return result


def runtime_matrix(binary: Path, golden: dict, work: Path, mapping=None, denominator=0) -> dict:
    raw = read_regular(binary, 128 * 1024 * 1024)
    require(raw[:7] == b"\x7fELF\x02\x01\x01" and os.access(binary, os.X_OK), "not fresh fixture ELF")
    outcomes = []
    for i, case in enumerate(golden["cases"]):
        env = {"PATH": os.defpath, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": str(work)}
        if mapping is not None:
            receipt = work / f"receipt-{i}"
            require(not receipt.exists(), "counter receipt already exists")
            env["R1COV_COUNTER_PATH"] = str(receipt)
        result = subprocess.run([str(binary), *case["argv"]], cwd=work, env=env,
                                capture_output=True, timeout=15)
        require(result.returncode == case["exit"] and result.stdout == case["stdout"].encode()
                and result.stderr == case["stderr"].encode(), f"fixture behavioral mismatch case {i}")
        item = {"case": i, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()}
        if mapping is not None:
            data = read_regular(receipt, 8 + MAX_EDGES)
            require(len(data) == len(MAGIC) + denominator and data.startswith(MAGIC) and set(data[len(MAGIC):]) <= {0, 1},
                    "invalid current-process counter receipt")
            hit = {n for n, value in enumerate(data[len(MAGIC):]) if value}
            item["candidate_labels_seen"] = sorted(label for label, eid in mapping.items() if eid in hit)
            item["literal_expected_labels"] = sorted(case["outcomes"])
        outcomes.append(item)
    suites = []
    if mapping is not None:
        for spec in golden["suites"]:
            hit = {x for i in spec["cases"] for x in outcomes[i]["candidate_labels_seen"]}
            suites.append({"cases": spec["cases"], "observed_candidate_label_count": len(hit),
                           "literal_expected_label_count": spec["hit"], "observed_missing": sorted(ALL_OUTCOMES - hit),
                           "literal_expected_missing": spec["missing"]})
    return {"binary_sha256": sha(raw), "cases": outcomes, "candidate_label_suites": suites}


def link_overlay(llvm: LLVM, fixture: Path, export: Path, inventory: dict, work: Path, clang: Path) -> Path:
    raw, script, shards, hashes = verify_export(export)
    require(sha(raw) == inventory["manifest_sha256"] and hashes == inventory["shard_sha256"],
            "export receipt differs before linking")
    fresh = scan(llvm, fixture, export, work)
    require(fresh == inventory, "second inventory differs")
    require(0 < len(inventory["edges"]) <= MAX_EDGES, "invalid counter size")
    counter_path = work / COUNTER
    counter_source = Path(__file__).resolve().parent / "counter.c"
    env = {"PATH": os.defpath, "HOME": str(work), "CC": str(clang), "JOBS": "2",
           "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    subprocess.run([str(clang), "-std=c11", "-O0", "-fPIC", f'-DR1COV_EDGES={len(inventory["edges"])}',
                    "-S", "-emit-llvm", str(counter_source), "-o", str(counter_path)],
                   cwd=work, env=env, check=True, timeout=60)
    counter = read_regular(counter_path, 2 * 1024 * 1024)
    rows = []
    for line in raw.decode().splitlines():
        match = SHARD.fullmatch(line)
        if match:
            name = match.group(1)
            changed = read_regular(work / name, 2 * MAX_IR_BYTES)
            rows.append(f"{name} {len(changed)} {sha(changed)}")
        else:
            rows.append(line)
    rows.append(f"{COUNTER} {len(counter)} {sha(counter)}")
    (work / "MANIFEST.txt").write_text("\n".join(rows) + "\n")
    (work / "bootstrap.sh").write_bytes(script)
    require(sha(read_regular(work / "bootstrap.sh", 131072)) == BOOTSTRAP_SHA, "bootstrap overlay differs")
    subprocess.run(["/bin/sh", str(work / "bootstrap.sh")], cwd=work, env=env,
                   check=True, timeout=600)
    result = work / "blood0"
    require(not result.is_symlink(), "overlay ELF symlink")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", choices=["baseline", "patched"], required=True)
    for name in ("fixture", "plain", "located", "binary", "llvm", "clang", "work", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(mode=0o700)
    golden = load_golden(args.fixture)
    require(args.clang.is_absolute() and args.clang.is_file(), "explicit Clang required")
    llvm = LLVM(args.llvm, 18)
    report = {"tag": args.tag, "fixture_sha256": SOURCE_SHA, "source_coverage_gate": "BLOCKED_UNVERIFIED_SOURCE_MAPPING",
              "status": "DIAGNOSTIC_ONLY_STOP_A", "normal_fixture": runtime_matrix(args.binary, golden, args.work),
              "plain": scan(llvm, args.fixture, args.plain), "located": scan(llvm, args.fixture, args.located)}
    mapping = source_candidates(report["located"], golden)
    report["literal_known_answer_suites_not_measured_coverage"] = golden["suites"]
    report["candidate_location_map"] = mapping
    if mapping is None:
        report["conclusion"] = "No exact predeclared two-leaf IR branch location match; no instrumented link or semantic claims."
    else:
        report["instrumented"] = runtime_matrix(
            link_overlay(llvm, args.fixture, args.located, report["located"], args.work / "overlay", args.clang),
            golden, args.work, mapping, len(report["located"]["edges"]))
        report["correlation_matches_literal_cases"] = all(
            item["candidate_labels_seen"] == item["literal_expected_labels"]
            for item in report["instrumented"]["cases"])
        report["conclusion"] = "Debug-location correlation evaluated, but no explicit source condition/outcome identity is emitted by route A. Source proof remains blocked."
    with args.report.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({"tag": args.tag, "status": report["status"], "source_gate": report["source_coverage_gate"],
                      "plain_edges": len(report["plain"]["edges"]), "located_edges": len(report["located"]["edges"]),
                      "located_unattributed": report["located"]["unattributed_count"], "exact_location_match": mapping is not None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
