"""Future CI-only fixed-fixture measurement adapter; do not run without gate.

Uses the previously frozen B-min validator's ordered native behavior checks,
not its executable source-inventory tool/prepare path. No fabricated AST IDs.
The caller must be the same isolated job that ran the pure native assertion.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from verify_fixture import run_static, strict_json, verify_native_receipt
from validate import canonical, read_regular, require, sha, elf, audit_emitted_ir, measure

VALIDATE_SHA = "750e63a7625ddb0dfaad3caf884d3fd4b8aba9e64cc0b8de90bd8763e43edcb0"
PROBE_SHA = "2b266c36ed1fa76508767d0bce3168bfc3b0f72299868d1fe37f8d744bfb4973"
COMPILER_SHA = "94a976eface5c6d2aa6e47ecc67791e0efbd041c6cc01b56c430428855e3d654"
ORIGINAL_PACKAGE_SHA = "4c2c84e0ace360f21ea02b5937af3bbaee8747364dd3b5a7ada4482f8014586a"
PACKAGE_SHA = "2d08a7ba8871c40d7bf0d03c0b924a913a22ffbcaa3eff12ff0c1923f30af030"
COUNTER_SHA = "d3e49b3abcd156bd74b05f14bcf5e8ad170328883a55d08d558b96a00e19e8f2"
COVERAGE_GATE = "BLOCKED_UNVERIFIED_SOURCE_MAPPING"


def check_inputs(a):
    static = run_static(a.bundle)
    require(static["status"] == "STATIC_LITERAL_CONTRACT_ONLY", "invalid fixed contract")
    test = read_regular(a.staged_test,32768)
    require(sha(test)==static["test_source_sha256"]==a.test_source_sha,
            "native assertion source differs from trusted staged source")
    require(read_regular(a.original_source,16384)==read_regular(a.bundle/"fixture/main.blood",16384),
            "actual original project differs")
    require(read_regular(a.transformed_source,32768)==read_regular(a.bundle/"fixture/expected-rewritten.blood",32768),
            "instrumented project differs from full literal proven by assertion")
    raw = read_regular(a.native_receipt,1048576)
    require(sha(raw)==a.native_receipt_sha, "native receipt changed")
    receipt_fields=verify_native_receipt(raw)
    require(sha(read_regular(a.bundle/"validate.py",65536))==VALIDATE_SHA
            and sha(read_regular(a.bundle/"probe.py",65536))==PROBE_SHA,
            "prior frozen validation helpers differ")
    require(sha(read_regular(a.original_source.parent/"package.blood",4096))==ORIGINAL_PACKAGE_SHA
            and sha(read_regular(a.transformed_source.parent/"package.blood",4096))==PACKAGE_SHA
            and sha(read_regular(a.transformed_source.parent/"ordered_counter.c",65536))==COUNTER_SHA,
            "original or instrumented package/sink differs")
    require(elf(a.compiler)==COMPILER_SHA,"compiler executable differs")
    labels=static["labels"]
    receipt={"status":"FIXED_LITERAL_EQUIVALENCE_NATIVE_TEST_SAME_JOB_ONLY",
             "source_coverage_gate":COVERAGE_GATE,
             "provenance_limit":"Caller must own fresh authorized exact native test invocation; receipt hash is not authorization or external attestation.",
             "static_contract":static,"native_receipt_fields":receipt_fields,
             "compiler_elf_sha256":COMPILER_SHA,
             "events":[{"label":k,"id":v} for k,v in sorted(labels.items(),key=lambda item:item[1])]}
    return receipt,{"labels":labels},strict_json(read_regular(a.bundle/"fixture/known-answer.json",16384))


def measured_build(a,receipt):
    result={"original_elf_sha256":elf(a.original_elf),"instrumented_elf_sha256":elf(a.instrumented_elf),
            "prepare_sha256":sha(canonical(receipt))}
    require(result["original_elf_sha256"]!=result["instrumented_elf_sha256"],"expected distinct binaries")
    result["instrumented_ir_sink_check"]=audit_emitted_ir(a.ir,a.llvm)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","staged-test","original-source","transformed-source","native-receipt","compiler",
                 "original-elf","instrumented-elf","ir","llvm","work","report"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--test-source-sha",required=True)
    p.add_argument("--native-receipt-sha",required=True)
    a=p.parse_args()
    receipt,parsed,golden=check_inputs(a)
    build=measured_build(a,receipt)
    # Exact reused ordered case runner expects only labels and per-event labels,
    # not parser arena indices; it verifies all 11 behavior outputs/ordered
    # event byte sequences, both ELF hashes and all 8 unions, including E_B:true.
    result=measure(a,receipt,parsed,golden,build)
    require(check_inputs(a)==(receipt,parsed,golden) and measured_build(a,receipt)==build,
            "same-job source/compiler/test/receipt or binary/IR changed")
    require(result["source_coverage_gate"]==COVERAGE_GATE and result["literal_suite_unions"][-1]["missing"]==["E_B:true"],
            "incorrect source gate or omitted outcome")
    result["status"]="NATIVE_FIXED_FIXTURE_CALIBRATION_AND_ORDERED_TRACES_ONLY"
    result["note"]="Actual native pure assertion equates transformed bytes for this sole frozen fixture; no emitted AST inventory or R1 source coverage denominator."
    with a.report.open("xb") as f:
        f.write(canonical(result))


if __name__=="__main__":
    main()
