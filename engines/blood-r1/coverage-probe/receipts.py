"""Closed evidence boundary for the test-only coverage job.

Digests are integrity links against a trusted same-job receipt, NOT signatures
or authorization. Only the approved same-repository workflow may supply inputs.
No subprocess execution occurs in this module.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import stat
from pathlib import Path

from probe import MAX_EDGES, MAX_IR_BYTES, require, ProbeError

MAX_EXPORT_BYTES = 512 * 1024 * 1024
METRIC = "EMITTED_IR_CONDITIONAL_OUTCOMES"
SOURCE_GATE = "BLOCKED_UNVERIFIED_SOURCE_MAPPING"
REPO = "fegome90-cmd/compilador_clinico"
BRANCH = "integration/blood-r1-promotion-probe"
JOB = "native-coverage-probe"
SOURCE_COMMIT = "d143172dbacbaa9c645abe3488a9cade1b2fdbf9"
SOURCE_MANIFEST = "cd8c300a99a1694f2d800a88014f8777549fa9446950e115944828a9c472db73"
TOOLCHAIN = "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a"
# Reconstructed from upstream v0.0.23 emitter's 17 literal string fragments,
# compiler/emit/emit_ir.blood blob d8169d642e5884c48795cd49f309b53861dadf28.
# Blood's literal $$ -> $ is covered by compiler/syntax/parse_string_tests.blood L62.
# Actual generated output still MUST match exactly in the first authorized CI.
BOOTSTRAP = "98f0e1a47e1cb1490a37f6cc77199947510734f1024ec1291f405babf6836f5b"
SOURCE_FILES = {
    "admit.blood", "conformance.blood", "conformance_printable.blood",
    "contract.blood", "feed.blood", "lossless_text.blood", "main.blood",
    "normalize.blood", "pipeline.blood", "policy.blood", "publish.blood",
    "record_json.blood", "record_repr.blood", "render_safety.blood",
    "renderer.blood", "selection.blood",
}
EXPORT_ARGS = ["build", "--emit", "ir", "--symbols", "--opt", "0", "--lto", "off"]

HEX = re.compile(r"[0-9a-f]{64}")
HEAD = re.compile(r"[0-9a-f]{40}")
NONCE = re.compile(r"[0-9a-f]{32}")
SHARD_NAME = re.compile(r"[0-9]{4}-[^ /\\]+\.ll")

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def check_digest(data: bytes, expected: str, label: str) -> None:
    require(type(expected) is str and HEX.fullmatch(expected) is not None, "invalid " + label + " digest")
    require(hmac.compare_digest(sha(data), expected), label + " digest differs")

def strict_json(raw: bytes):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, "duplicate JSON member")
            result[k] = v
        return result
    def invalid(_):
        raise ProbeError("nonfinite JSON constant")
    def number(s):
        v = float(s)
        require(math.isfinite(v), "nonfinite JSON number")
        return v
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid, parse_float=number)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ProbeError("invalid JSON evidence") from exc

def canonical(data: dict) -> bytes:
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode()

def exact_keys(obj, expected: set[str], label: str):
    require(type(obj) is dict and set(obj) == expected, "unknown/missing " + label + " members")

def uint(value, limit: int) -> bool:
    return type(value) is int and 0 <= value <= limit

def job_context() -> dict:
    """Only called inside the separately authorized, exact restricted CI job.

    Environment metadata is not a cryptographic attestation; trust the actual
    pinned workflow, checkout and same-job step output, not arbitrary callers.
    """
    e = os.environ
    require(e.get("GITHUB_ACTIONS") == "true" and e.get("GITHUB_EVENT_NAME") == "pull_request"
            and e.get("GITHUB_REPOSITORY") == REPO and e.get("GITHUB_HEAD_REF") == BRANCH
            and e.get("GITHUB_JOB") == JOB, "not the controlled coverage CI job")
    run, attempt = e.get("GITHUB_RUN_ID",""), e.get("GITHUB_RUN_ATTEMPT","")
    head, nonce = e.get("R1_COV_REVIEWED_HEAD",""), e.get("R1_COV_JOB_NONCE","")
    require(re.fullmatch(r"[1-9][0-9]*",run) is not None and re.fullmatch(r"[1-9][0-9]*",attempt) is not None
            and HEAD.fullmatch(head) is not None and NONCE.fullmatch(nonce) is not None,
            "invalid same-job identity")
    return {"repo": REPO, "branch": BRANCH, "job": JOB, "run": run, "attempt": attempt,
            "reviewed_head": head, "job_nonce": nonce, "event": "pull_request"}

def export_record(job: dict, binary_digest: str) -> dict:
    require(HEX.fullmatch(binary_digest) is not None, "invalid compiler ELF digest")
    return {"job": job, "compiler": "Blood 0.0.23", "compiler_binary_sha256": binary_digest,
            "compiler_archive_sha256": TOOLCHAIN, "source_manifest_sha256": SOURCE_MANIFEST,
            "reviewed_source_commit": SOURCE_COMMIT, "export_args": EXPORT_ARGS,
            "origin": "CONTROLLED_PINNED_COMPILER_FRESH_EXPORT"}

def verify_bootstrap(raw: bytes) -> None:
    require(len(raw) == 1384, "upstream POSIX bootstrap size differs")
    check_digest(raw, BOOTSTRAP, "pinned upstream POSIX bootstrap")

def export_files(root: Path) -> list[dict]:
    """Bind every staged export file, not just the manifest/script/shards.

    Only used on the fresh compiler-created controlled export. No symlink,
    device, prebuilt object, external path or arbitrary operator script.
    """
    require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(), "invalid export root")
    records, total = [], 0
    for path in sorted(root.rglob("*"), key=lambda p:p.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix()
        st = path.lstat()
        require(stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode), "nonregular export object")
        require(".obj" not in Path(rel).parts and path.name not in {"blood0","9999-r1-coverage-counter.ll"}, "export not fresh")
        if stat.S_ISDIR(st.st_mode):
            continue
        require(path.resolve(strict=True) == path and st.st_size <= MAX_IR_BYTES, "invalid export file")
        total += st.st_size
        require(total <= MAX_EXPORT_BYTES, "export exceeds byte bound")
        raw = path.read_bytes()
        require(len(raw) == st.st_size, "export size changed")
        records.append({"path":rel,"bytes":len(raw),"sha256":sha(raw)})
    return records

def inventory(raw: bytes, expected_sha: str, job: dict) -> dict:
    check_digest(raw, expected_sha, "trusted inventory")
    d = strict_json(raw)
    exact_keys(d, {"metric","source_coverage_gate","llvm_version","shards","measured","denominator","ir_percent",
        "not_observed_source_files","external_decision_sites","unattributed_sites","uncovered","edges",
        "source_manifest_sha256","reviewed_source_commit","source_paths","excluded_paths","upstream_manifest_sha256",
        "upstream_bootstrap_sha256","shard_receipts","export_provenance","export_files"}, "inventory")
    require(d["metric"] == METRIC and d["source_coverage_gate"] == SOURCE_GATE, "unknown metric or source gate")
    require(d["source_manifest_sha256"] == SOURCE_MANIFEST and d["reviewed_source_commit"] == SOURCE_COMMIT
            and d["upstream_bootstrap_sha256"] == BOOTSTRAP and type(d["upstream_manifest_sha256"]) is str
            and HEX.fullmatch(d["upstream_manifest_sha256"]) is not None, "inventory source/export pin differs")
    e = d["export_provenance"]
    exact_keys(e, set(export_record(job, "0"*64)), "export provenance")
    require(type(e["compiler_binary_sha256"]) is str and HEX.fullmatch(e["compiler_binary_sha256"]) is not None
            and e == export_record(job, e["compiler_binary_sha256"]), "export from different/untrusted job")
    n = d["denominator"]
    require(uint(n,MAX_EDGES) and n > 0 and type(d["measured"]) is int and d["measured"] == 0
            and type(d["ir_percent"]) in (float,int) and d["ir_percent"] == 0,
            "invalid prepared inventory denominator/hits")
    require(type(d["llvm_version"]) is list and len(d["llvm_version"]) == 3
            and all(uint(v,1000) for v in d["llvm_version"]) and d["llvm_version"][0] > 0, "invalid LLVM version")
    require(type(d["shards"]) is list and all(type(x) is str and SHARD_NAME.fullmatch(x) for x in d["shards"])
            and d["shards"] == sorted(set(d["shards"])) and bool(d["shards"]), "invalid shard inventory")
    require(d["source_paths"] == sorted(SOURCE_FILES) and d["excluded_paths"] ==
            {"boundary_tests.blood":"test-only","package.blood":"package declaration"}, "source scope differs")
    require(type(d["not_observed_source_files"]) is list and all(type(x) is str and x in SOURCE_FILES for x in d["not_observed_source_files"])
            and d["not_observed_source_files"] == sorted(set(d["not_observed_source_files"]))
            and uint(d["external_decision_sites"], MAX_EDGES) and type(d["unattributed_sites"]) is list
            and all(type(x) is dict for x in d["unattributed_sites"]), "invalid unattributed inventory")
    edges = d["edges"]
    require(type(edges) is list and len(edges) == n, "edge denominator mismatch")
    checks = {"id","shard","function","block","kind","outcome","function_file","branch_file","line","column"}
    groups = {}
    for idx, item in enumerate(edges):
        exact_keys(item, checks, "edge")
        require(type(item["id"]) is int and item["id"] == idx, "edge IDs not canonical integers")
        require(type(item["shard"]) is str and item["shard"] in d["shards"] and
                type(item["function"]) is str and bool(item["function"]) and
                all(uint(item[k], 2**32-1) for k in ("block","line","column")) and
                all(item[k] is None or type(item[k]) is str for k in ("function_file","branch_file")) and
                item["kind"] in ("br","switch") and type(item["outcome"]) is str and
                (item["function_file"] in SOURCE_FILES or item["branch_file"] in SOURCE_FILES),
                "invalid edge metadata")
        key = (item["shard"], item["function"], item["block"])
        groups.setdefault(key,[]).append((item["kind"],item["outcome"]))
    for group in groups.values():
        if group[0][0] == "br":
            require(group == [("br","true"),("br","false")], "conditional outcomes differ")
        else:
            require(len(group) >= 2 and group == [("switch","default")] +
                    [("switch",f"case-{i}") for i in range(1,len(group))], "switch outcomes differ")
    # Exact canonical content match avoids Python bool == int equivalence.
    require(type(d["uncovered"]) is list and canonical({"edges":d["uncovered"]}) == canonical({"edges":edges}),
            "prepared inventory hides uncovered outcomes")
    receipts = d["shard_receipts"]
    require(type(receipts) is list and len(receipts) == len(d["shards"]), "missing shard receipts")
    for idx, item in enumerate(receipts):
        exact_keys(item,{"path","base_bytes","base_sha256","instrumented_bytes","instrumented_sha256"},"shard receipt")
        require(item["path"] == d["shards"][idx] and uint(item["base_bytes"], MAX_IR_BYTES) and item["base_bytes"] > 0
                and uint(item["instrumented_bytes"],MAX_IR_BYTES*2) and item["instrumented_bytes"] > 0
                and all(type(item[k]) is str and HEX.fullmatch(item[k]) is not None for k in ("base_sha256","instrumented_sha256")),
                "invalid shard receipt")
    export = d["export_files"]
    require(type(export) is list and 0 < len(export), "missing export files")
    paths = []
    files = {}
    for item in export:
        exact_keys(item, {"path","bytes","sha256"}, "export file")
        path = item["path"]
        require(type(path) is str and bool(path) and not Path(path).is_absolute() and
                Path(path).as_posix() == path and ".." not in Path(path).parts and ".obj" not in Path(path).parts and
                Path(path).name not in {"blood0","9999-r1-coverage-counter.ll"} and
                uint(item["bytes"], MAX_IR_BYTES) and type(item["sha256"]) is str and HEX.fullmatch(item["sha256"]),
                "invalid export file receipt")
        paths.append(path)
        files[path] = item
    require(len(files) == len(paths) and paths == sorted(paths) and sum(f["bytes"] for f in export) <= MAX_EXPORT_BYTES,
            "duplicate/unsorted or oversized export inventory")
    require(files.get("MANIFEST.txt",{}).get("sha256") == d["upstream_manifest_sha256"] and
            files.get("bootstrap.sh",{}).get("sha256") == BOOTSTRAP and files.get("bootstrap.sh",{}).get("bytes") == 1384 and
            all(files.get(r["path"],{}).get("sha256") == r["base_sha256"] and
                files.get(r["path"],{}).get("bytes") == r["base_bytes"] for r in receipts),
            "export receipts differ from exact manifest, bootstrap or shards")
    return d

def link_record(raw_inventory: bytes, inv: dict, binary: bytes, counter: bytes, job: dict) -> dict:
    return {"kind":"BLOOD_R1_TEST_ONLY_LINK_RECEIPT_V1","job":job,
            "inventory_sha256":sha(raw_inventory),"instrumented_elf_sha256":sha(binary),
            "instrumented_elf_bytes":len(binary),"metric":METRIC,"denominator":inv["denominator"],
            "source_manifest_sha256":SOURCE_MANIFEST,"reviewed_source_commit":SOURCE_COMMIT,
            "upstream_bootstrap_sha256":inv["upstream_bootstrap_sha256"],
            "upstream_manifest_sha256":inv["upstream_manifest_sha256"],
            "export_provenance":inv["export_provenance"],"counter_source_sha256":sha(counter),
            "source_coverage_gate":SOURCE_GATE}

def verify_link(raw_receipt: bytes, expected_receipt_sha: str, raw_inventory: bytes, binary: bytes, counter: bytes, job: dict) -> dict:
    check_digest(raw_receipt, expected_receipt_sha, "trusted link receipt")
    receipt = strict_json(raw_receipt)
    require(type(receipt) is dict and type(receipt.get("inventory_sha256")) is str, "invalid link receipt")
    inv = inventory(raw_inventory, receipt["inventory_sha256"], job)
    require(raw_receipt == canonical(link_record(raw_inventory, inv, binary, counter, job)),
            "link receipt does not bind exact inventory, executable, metric, pins and job")
    return inv
