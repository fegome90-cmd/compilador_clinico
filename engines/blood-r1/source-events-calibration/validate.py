"""Validate one original-source AST inventory, scratch rewrite and ordered traces.

No source coverage certificate: only the fixed synthetic fixture is eligible.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess

SCOPE = {"same_line", "negate", "choose", "elided", "main"}
FIXTURE_SHA = "82e87e0a48e3005537c4a1b5ee988604add55b39941b4b3fb08e5a8a3eb3c84b"
GOLD_SHA = "44da086372b2ec02560d1b2924d59ef343912330581ec04b96ce50ecab5b6a40"
ORIGINAL_PACKAGE_SHA = "4c2c84e0ace360f21ea02b5937af3bbaee8747364dd3b5a7ada4482f8014586a"
COUNTER_SHA = "d3e49b3abcd156bd74b05f14bcf5e8ad170328883a55d08d558b96a00e19e8f2"
INSTRUMENTED_PACKAGE_SHA = "2d08a7ba8871c40d7bf0d03c0b924a913a22ffbcaa3eff12ff0c1923f30af030"
OFFICIAL_COMPILER_ELF_SHA = "94a976eface5c6d2aa6e47ecc67791e0efbd041c6cc01b56c430428855e3d654"
MAGIC = b"BPROBE1\n"
MAX_EVENTS = 64
HELPERS = b'''
extern service SourceProbeSink {
    fn hit(id: u32) = "blood_source_probe_b_hit"
}

priv fn source_probe_bool(false_id: u32, true_id: u32, value: bool) -> bool needs { SourceProbeSink } {
    SourceProbeSink.hit(if value { true_id } else { false_id })
    value
}

priv fn source_probe_arm(id: u32) needs { SourceProbeSink } {
    SourceProbeSink.hit(id)
}
'''


def require(test, reason):
    if not test:
        raise ValueError(reason)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(doc) -> bytes:
    return (json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def read_regular(path: Path, limit: int) -> bytes:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and 0 <= info.st_size <= limit, "invalid input type/size")
    raw = path.read_bytes()
    require(len(raw) == info.st_size, "input changed")
    return raw


def uint(s: str, limit=1_000_000) -> int:
    require(re.fullmatch(r"0|[1-9][0-9]{0,7}", s) is not None, "invalid AST/inventory integer")
    val = int(s)
    require(val <= limit, "AST/inventory integer bound")
    return val


def original_inputs(fixture: Path) -> tuple[bytes, dict]:
    source = read_regular(fixture / "main.blood", 16384)
    golden_raw = read_regular(fixture / "known-answer.json", 16384)
    require(sha(source) == FIXTURE_SHA and sha(golden_raw) == GOLD_SHA, "original fixture or literal golden differs")
    require(sha(read_regular(fixture / "package.blood", 4096)) == ORIGINAL_PACKAGE_SHA, "original package differs")
    g = json.loads(golden_raw)
    require(g["source_sha256"] == sha(source), "golden source anchor differs")
    return source, g


def parse_inventory(source: bytes, raw: bytes, golden: dict) -> dict:
    """The TSV comes from an actual compiler parser. The independent literal only validates it."""
    require(golden.get("source_sha256") == sha(source), "original source fingerprint differs")
    require(len(raw) <= 16384 and raw.endswith(b"\n") and b"\r" not in raw and b"\0" not in raw, "bad inventory framing")
    rows = raw.decode("ascii").splitlines()
    require(0 < len(rows) <= 64, "bad inventory row count")
    fns, events, edits, all_expr_ids = {}, [], [], set()
    matches = {}
    current = None
    end_count = None
    semantic_id = 0
    gold_by_range = {(s["def"], s["kind"], *s["byte_span"]): s for s in golden["sites"]}
    require(len(gold_by_range) == len(golden["sites"]), "ambiguous independent expected inventory")
    seen_sites = set()

    def bounds(lo, hi):
        require(0 <= lo < hi <= len(source), "bad original span")
        source[lo:hi].decode("utf-8")
        require(not (lo and source[lo-1:lo+1] == b"\r\n") and not (hi and source[hi-1:hi+1] == b"\r\n"), "split newline")

    def ast_id(s):
        val = uint(s)
        require(val not in all_expr_ids, "duplicate original AST expression id")
        all_expr_ids.add(val)
        return val

    def expected(name, kind, lo, hi):
        key = (name, kind, lo, hi)
        require(key in gold_by_range and key not in seen_sites, "unexpected/duplicate source site")
        site = gold_by_range[key]
        require(source[lo:hi].decode() == site["expression"], "source site text differs")
        seen_sites.add(key)
        return site

    def add_event(site, lo, hi, expr, outcome, explicit_id, ordinal=None, parent_expr=None):
        nonlocal semantic_id
        val = uint(explicit_id, 63)
        require(val == semantic_id, "outcome IDs must be dense original source order")
        semantic_id += 1
        original = {"path": golden["source"], "source_sha256": sha(source), "def": site["def"],
                    "surface_expr_id": expr, "byte_span": [lo, hi], "kind": site["kind"], "arm_ordinal": ordinal,
                    "outcome": outcome, "match_expr_id": parent_expr}
        events.append({"id": val, "label": site["id"] + ":" + outcome, "origin": original,
                       "semantic_outcome_key": sha(canonical(original))})

    for i, line in enumerate(rows):
        cols = line.split("\t")
        tag = cols[0]
        require(end_count is None, "data after inventory end")
        if tag == "END":
            require(len(cols) == 2 and i == len(rows)-1, "bad inventory termination")
            end_count = uint(cols[1], 64)
            continue
        require(len(cols) >= 2 and cols[1] in SCOPE, "foreign fixture definition")
        name = cols[1]
        if tag == "F":
            require(len(cols) == 6 and name not in fns, "duplicate or malformed function")
            lo, hi, item_lo, item_hi = [uint(v, len(source)) for v in cols[2:]]
            bounds(lo, hi)
            bounds(item_lo, item_hi)
            require(item_lo < lo < hi <= item_hi and source[lo:lo+1] == b"{" and source[hi-1:hi] == b"}",
                    "function body/source bounds differ")
            require(re.search(rb"\bfn\s+" + name.encode() + rb"\(", source[item_lo:lo]) is not None,
                    "function name does not match original source")
            require(not any(item_lo < other["item_hi"] and other["item_lo"] < item_hi for other in fns.values()),
                    "overlapping fixture functions")
            fns[name] = {"lo": lo, "hi": hi, "item_lo": item_lo, "item_hi": item_hi}
            current = name
            if name == "main":
                edits.append((lo, hi, b"{ provide { SourceProbeSink } " + source[lo:hi] + b" }"))
            else:
                edits.append((lo, lo, b"needs { SourceProbeSink } "))
            continue
        require(current == name and name != "main", "site outside selected original function")
        if tag == "B":
            require(len(cols) == 7 and name != "choose", "malformed boolean leaf")
            lo, hi = uint(cols[2], len(source)), uint(cols[3], len(source))
            bounds(lo, hi)
            require(fns[name]["lo"] < lo < hi < fns[name]["hi"], "leaf escaped source function")
            expr = ast_id(cols[4])
            site = expected(name, "bool_leaf", lo, hi)
            require(site["outcomes"] == ["false", "true"], "ill-defined literal truth outcomes")
            false_id, true_id = uint(cols[5], 63), uint(cols[6], 63)
            add_event(site, lo, hi, expr, "false", cols[5])
            add_event(site, lo, hi, expr, "true", cols[6])
            edits.append((lo, hi, f"source_probe_bool({false_id}u32, {true_id}u32, ".encode()+source[lo:hi]+b")"))
        elif tag == "M":
            require(len(cols) == 6 and name == "choose" and name not in matches, "bad source match")
            lo, hi = uint(cols[2], len(source)), uint(cols[3], len(source))
            bounds(lo, hi)
            require(fns[name]["lo"] < lo < hi < fns[name]["hi"], "match escaped source function")
            site = expected(name, "match_decision", lo, hi)
            expr = ast_id(cols[4])
            total = uint(cols[5], 8)
            require(total == len(site["arms"]) == len(site["outcomes"]), "source arm inventory differs")
            matches[name] = {"site": site, "root_expr": expr, "next_arm": 0, "total": total}
        elif tag == "A":
            require(len(cols) == 7 and name in matches, "unexpected source arm")
            m = matches[name]
            arm = uint(cols[2], 7)
            require(arm == m["next_arm"] < m["total"], "duplicate/reordered source arm")
            m["next_arm"] += 1
            lo, hi = uint(cols[3], len(source)), uint(cols[4], len(source))
            bounds(lo, hi)
            site = m["site"]
            arm_gold = site["arms"][arm]
            require(arm_gold["ordinal"] == arm and arm_gold["body_byte_span"] == [lo, hi] and source[lo:hi].decode() == arm_gold["body"],
                    "match arm identity or original body span differs")
            expr = ast_id(cols[5])
            val = uint(cols[6], 63)
            add_event(site, lo, hi, expr, site["outcomes"][arm], cols[6], arm, m["root_expr"])
            edits.append((lo, hi, f"{{ source_probe_arm({val}u32); ".encode()+source[lo:hi]+b" }"))
        else:
            raise ValueError("unknown original AST inventory record")
    require(set(fns) == SCOPE and seen_sites == set(gold_by_range), "missing source inventory/function")
    require(end_count == semantic_id == 15 and all(m["next_arm"] == m["total"] for m in matches.values()),
            "missing or extra declared source outcomes")
    labels = {e["label"]: e["id"] for e in events}
    require(len(labels) == len(events) == len({e["semantic_outcome_key"] for e in events}), "ambiguous source identity")
    require(set(labels) == {s["id"]+":"+o for s in golden["sites"] for o in s["outcomes"]}, "declared source inventory differs")
    edits.append((len(source), len(source), HELPERS))
    return {"events": events, "labels": labels, "functions": fns, "edits": edits}


def apply_edits(source: bytes, edits: list[tuple[int,int,bytes]]) -> bytes:
    """Independent byte replay of parser-derived spans; no text-search rewrite."""
    out = bytearray()
    pos = 0
    prev = None
    for lo, hi, after in sorted(edits, key=lambda e: (e[1], e[0] == e[1], -e[0])):
        require(pos <= lo <= hi <= len(source) and prev != (lo, hi), "overlapping/duplicate source edit")
        source[:lo].decode("utf-8")
        source[:hi].decode("utf-8")
        require(not (lo and source[lo-1:lo+1] == b"\r\n") and not (hi and source[hi-1:hi+1] == b"\r\n"),
                "source edit splits newline")
        out.extend(source[pos:lo])
        out.extend(after)
        pos = hi
        prev = (lo, hi)
    out.extend(source[pos:])
    return bytes(out)


def exact_trace(raw: bytes, expected: list[int], known: set[int]) -> list[int]:
    require(raw.startswith(MAGIC) and len(MAGIC) <= len(raw) <= len(MAGIC) + 4*MAX_EVENTS and
            (len(raw)-len(MAGIC)) % 4 == 0, "missing/malformed/overflow event trace")
    ids = [value[0] for value in struct.iter_unpack("<I", raw[len(MAGIC):])]
    require(all(id in known for id in ids), "foreign source outcome ID")
    require(ids == expected, "missing, duplicate, reordered or wrong-polarity source event")
    return ids


def verify_receipt(raw: bytes, expected_sha: str, current: dict, reason: str) -> None:
    require(sha(raw) == expected_sha and raw == canonical(current), reason)


def elf(path: Path) -> str:
    data = read_regular(path, 128 * 1024 * 1024)
    require(data[:7] == b"\x7fELF\x02\x01\x01" and os.access(path, os.X_OK), "expected executable ELF")
    return sha(data)


def prepare(fixture: Path, inventory: Path, transformed: Path, helper: Path, compiler: Path,
            counter: Path, package: Path) -> tuple[dict, dict, dict]:
    source, golden = original_inputs(fixture)
    raw = read_regular(inventory, 16384)
    parsed = parse_inventory(source, raw, golden)
    changed = read_regular(transformed, 32768)
    require(changed == apply_edits(source, parsed["edits"]), "Blood rewrite differs from independent exact span replay")
    require(sha(read_regular(counter, 65536)) == COUNTER_SHA and sha(read_regular(package,4096)) == INSTRUMENTED_PACKAGE_SHA,
            "exact ordered sink or instrumented package differs")
    require(elf(compiler) == OFFICIAL_COMPILER_ELF_SHA, "official Blood compiler ELF differs")
    receipt = {"status": "INDEPENDENT_SURFACE_AST_INVENTORY_VERIFIED_EXECUTION_PENDING",
               "source_coverage_gate": "BLOCKED_UNVERIFIED_SOURCE_MAPPING",
               "inventory_kind": "blood.Surface.original_spans; original typed check separate; persisted typed SourceMap not certified",
               "original_sha256": sha(source), "inventory_sha256": sha(raw), "transformed_sha256": sha(changed),
               "helper_elf_sha256": elf(helper), "compiler_elf_sha256": elf(compiler),
               "trace_counter_sha256": sha(read_regular(counter, 65536)),
               "instrumented_package_sha256": sha(read_regular(package,4096)),
               "events": parsed["events"]}
    return receipt, parsed, golden


def run_case(binary: Path, argv: list[str], work: Path, trace=None):
    env = {"PATH": os.defpath, "HOME": str(work), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    if trace is not None:
        require(trace.is_absolute() and not trace.exists() and not trace.is_symlink(), "stale trace path")
        env["BLOOD_SOURCE_PROBE_TRACE"] = str(trace)
    p = subprocess.run([str(binary), *argv], cwd=work, env=env, capture_output=True, timeout=15)
    return {"stdout": p.stdout.decode("utf-8"), "stderr": p.stderr.decode("utf-8"), "exit": p.returncode}


def audit_emitted_ir(root: Path, library: Path) -> dict:
    """Positive structural check only: the normal FFI sink exists in actual LLVM IR.
    No attribution by debug coordinates, symbol heuristics, branch or call counts.
    """
    from probe import LLVM, P
    require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(), "noncanonical fixture IR directory")
    manifest = read_regular(root/"MANIFEST.txt", 2*1024*1024).decode()
    shards = {}
    for line in manifest.splitlines():
        m = re.fullmatch(r"([0-9]{4}-[^ /\\]+\.ll) ([0-9]+) ([0-9a-fA-F]+)", line)
        if m:
            name, size, _digest = m.groups()
            require(name not in shards and 0 < int(size) <= 128*1024*1024, "invalid fixture shard receipt")
            shards[name] = int(size)
        elif re.match(r"[0-9]{4}-", line):
            raise ValueError("malformed fixture shard receipt")
    require(bool(shards) and len(shards) <= 256 and sum(shards.values()) <= 512*1024*1024,
            "invalid fixture IR inventory")
    require(set(shards) == {p.name for p in root.glob("*.ll")}, "shards differ from manifest")
    llvm = LLVM(library, 18)
    for fn in ("GetFirstInstruction","GetNextInstruction","IsACallInst","GetCalledValue"):
        llvm.bind(fn, P, P)
    count = 0
    hashes = {}
    for name, size in sorted(shards.items()):
        raw = read_regular(root/name, 128*1024*1024)
        require(len(raw)==size, "IR shard size differs")
        hashes[name] = sha(raw)
        ctx = llvm.ContextCreate()
        mod = None
        try:
            mod = llvm.parse(ctx, raw, name)
            fn = llvm.GetFirstFunction(mod)
            while fn:
                bb = llvm.GetFirstBasicBlock(fn)
                while bb:
                    inst = llvm.GetFirstInstruction(bb)
                    while inst:
                        if llvm.IsACallInst(inst):
                            target = llvm.GetCalledValue(inst)
                            if target and llvm.name(target) == "blood_source_probe_b_hit":
                                count += 1
                        inst = llvm.GetNextInstruction(inst)
                    bb = llvm.GetNextBasicBlock(bb)
                fn = llvm.GetNextFunction(fn)
        finally:
            if mod:
                llvm.DisposeModule(mod)
            llvm.ContextDispose(ctx)
    require(count > 0, "actual instrumented normal FFI sink call absent")
    return {"metric":"DIRECT_FFI_CALL_EXISTENCE_NOT_COVERAGE", "direct_sink_calls":count,
            "shard_sha256":hashes, "llvm_version":list(llvm.version)}


def seal_build(args, receipt):
    hashes = {"original_elf_sha256": elf(args.original_elf), "instrumented_elf_sha256": elf(args.instrumented_elf)}
    require(hashes["original_elf_sha256"] != hashes["instrumented_elf_sha256"], "instrumented ELF not distinct")
    return {"prepare_sha256": sha(canonical(receipt)), **hashes,
            "instrumented_ir_sink_check": audit_emitted_ir(args.ir, args.llvm)}


def measure(args, receipt, parsed, golden, build):
    require(args.work.is_absolute() and not args.work.exists(), "expected fresh private run directory")
    args.work.mkdir(mode=0o700)
    hashes = {k:build[k] for k in ("original_elf_sha256","instrumented_elf_sha256")}
    ir_receipt = build["instrumented_ir_sink_check"]
    labels = parsed["labels"]
    reverse = {id:label for label,id in labels.items()}
    observed = []
    for i, case in enumerate(golden["cases"]):
        behavior = {k:case[k] for k in ("stdout","stderr","exit")}
        require(run_case(args.original_elf, case["argv"], args.work) == behavior, "original native fixture mismatch")
        trace = args.work / f"trace-{i}"
        require(run_case(args.instrumented_elf, case["argv"], args.work, trace) == behavior, "instrumented native fixture mismatch")
        raw = read_regular(trace, len(MAGIC) + 4*MAX_EVENTS)
        require(stat.S_IMODE(trace.stat().st_mode) == 0o600, "unexpected trace mode")
        ids = exact_trace(raw, [labels[v] for v in case["expected_semantic_events"]], set(reverse))
        observed.append({"case": i, "behavior": behavior, "ordered_events": [reverse[id] for id in ids],
                         "trace_sha256": sha(raw), "event_count": len(ids)})
    require(elf(args.original_elf) == hashes["original_elf_sha256"] and elf(args.instrumented_elf) == hashes["instrumented_elf_sha256"],
            "fixture executable changed")
    suites = []
    for suite in golden["suites"]:
        allowed = {e["label"] for e in receipt["events"] if e["label"].split(":")[0] in suite["scope"]}
        hits = {label for i in suite["cases"] for label in observed[i]["ordered_events"]}
        require(hits <= allowed and len(allowed) == suite["declared_outcomes"] and len(hits) == suite["expected_hits"]
                and allowed-hits == set(suite["missing"]), "ordered literal suite OR mismatch")
        suites.append({"scope": suite["scope"], "cases": suite["cases"], "observed_unique": len(hits),
                       "declared_fixture_outcomes": len(allowed), "missing": sorted(allowed-hits)})
    require(suites[-1]["missing"] == ["E_B:true"] and suites[-1]["declared_fixture_outcomes"] == 15,
            "constant false outcome improperly excluded")
    return {"status":"SYNTHETIC_ORDERED_SOURCE_EVENT_FEASIBILITY_PASS_ONLY",
            "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING", "receipt": receipt, **hashes,
            "observed": observed, "literal_suite_unions": suites, "instrumented_ir_sink_check": ir_receipt,
            "trusted_build_receipt_sha256": sha(canonical(build)),
            "note":"Only instrumented fixture events. Not actual uninstrumented source denominator or R1 coverage certification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "seal", "measure"])
    for name in ("fixture", "inventory", "transformed", "helper", "compiler", "counter", "package", "receipt"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--receipt-sha")
    parser.add_argument("--build-receipt",type=Path)
    parser.add_argument("--build-receipt-sha")
    for name in ("original-elf", "instrumented-elf", "ir", "llvm", "work", "report"):
        parser.add_argument("--"+name, type=Path)
    a = parser.parse_args()
    receipt, parsed, golden = prepare(a.fixture,a.inventory,a.transformed,a.helper,a.compiler,a.counter,a.package)
    if a.mode == "prepare":
        with a.receipt.open("xb") as f:
            f.write(canonical(receipt))
        print(json.dumps({"status": receipt["status"], "sha256": sha(canonical(receipt)), "outcomes": len(receipt["events"])}))
        return
    require(a.receipt_sha is not None and all((a.original_elf,a.instrumented_elf,a.ir,a.llvm,a.build_receipt)), "missing build receipt inputs")
    raw = read_regular(a.receipt, 131072)
    verify_receipt(raw, a.receipt_sha, receipt, "stale or changed original/rewrite receipt")
    build = seal_build(a, receipt)
    if a.mode == "seal":
        with a.build_receipt.open("xb") as f:
            f.write(canonical(build))
        print(json.dumps({"status":"SAME_JOB_BUILD_RECEIPT_CREATED_NOT_EXECUTED","sha256":sha(canonical(build))}))
        return
    require(a.build_receipt_sha is not None and a.work is not None and a.report is not None, "missing measure inputs")
    build_raw = read_regular(a.build_receipt, 131072)
    verify_receipt(build_raw, a.build_receipt_sha, build, "stale or mixed binary/IR build receipt")
    result = measure(a, receipt, parsed, golden, build)
    after, _, _ = prepare(a.fixture,a.inventory,a.transformed,a.helper,a.compiler,a.counter,a.package)
    require(after == receipt and sha(read_regular(a.receipt,131072)) == a.receipt_sha, "source/compiler/receipt changed during measurement")
    require(seal_build(a, receipt)==build and sha(read_regular(a.build_receipt,131072))==a.build_receipt_sha,
            "binary, emitted IR or build receipt changed during measurement")
    with a.report.open("xb") as f:
        f.write(canonical(result))
    print(json.dumps({"status": result["status"], "cases": len(result["observed"]),
                      "unions": [s["observed_unique"] for s in result["literal_suite_unions"]],
                      "source_coverage_gate": result["source_coverage_gate"]}))


if __name__ == "__main__":
    main()
