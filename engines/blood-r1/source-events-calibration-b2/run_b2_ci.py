"""Same-job B2 native acceptance adapter. No executable helper or product coverage.

Reuse exact #32 receipt predicate (selected title only), behavior runner,
bounded trace parser and genuine LLVM structural witness. No change to #32.
Do not use outside the exact, separately authorized one-shot workflow.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys

B2_TITLE = "new B2 fixed typed propagation and catch calibration"
OLD_TITLE = "B-min fixture native calibration"
PR32 = "bbe717d31674499490f564cda5234d77a4ee7849"
PR32_MISSING = ["E_B:true"]
COVERAGE_GATE = "BLOCKED_UNVERIFIED_SOURCE_MAPPING"
COMPILER_SHA = "94a976eface5c6d2aa6e47ecc67791e0efbd041c6cc01b56c430428855e3d654"
REUSE_PINS = {
    "verify_fixture.py": "e975e7450a8e2e6e5a228330b99a820ae1673a63e5d2e70cc1c9230248555ed8",
    "validate.py": "750e63a7625ddb0dfaad3caf884d3fd4b8aba9e64cc0b8de90bd8763e43edcb0",
    "probe.py": "2b266c36ed1fa76508767d0bce3168bfc3b0f72299868d1fe37f8d744bfb4973",
    "safe_extract.py": "986c6ee3a19825de6b2db4ee20de7b88e5c872b70f4e4db4c6f2b7e3c9f9ba0f"
}
FIXTURE_PINS = {
    "README.md": "53dc3bac25edba072f1b389c29774a20c455a54fbfb0ae584318116fad6ae654",
    "fixture/expected-inventory.tsv": "5dc30fe8caab74000d59776aef5970ad4d8f31f063782fa9c71ec1a1f8d0efdd",
    "fixture/expected-rewritten.blood": "9e2441ba59a3475a695dd27a73ac383d498ac9850c6f3564a1f36c53c1028009",
    "fixture/known-answer.json": "8cea8870e876b0275136cedf0c1ae59a64502ff39f76462ff9011c527ec03a0a",
    "fixture/main.blood": "ada46cc8fbd275851fb07bc67130edaa56e01e9287d8ff7d96d0300dd2dad984",
    "fixture/package.blood": "40a360d87c30c0adbb140ef7e0b17308c722feab97fc4a0fced3964de24c1ba3",
    "instrumented-package.blood": "0beb1a2f8948699e422ccfa7be03b6a6645f2988c591b785175d25c57a6c872b",
    "ordered_counter.c": "d3e49b3abcd156bd74b05f14bcf5e8ad170328883a55d08d558b96a00e19e8f2",
    "source_events_b2_native_tests.blood": "f7f2fb00e8775c0454b07440b79de6e79d0ab55bf96c9fcd1a6bf76f30507909",
    "verify_b2.py": "a9de66cd2381e83a571fb09a964f082391abe93d11b6c442a147c2a243d66ad8"
}
BEHAVIOR_KEYS = ("stdout","stderr","exit")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, limit):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_size <= limit, "nonregular or oversized input")
    data = path.read_bytes()
    require(len(data) == info.st_size, "input length changed")
    return data


def check_pins(root, pins):
    for path, digest in pins.items():
        require(sha(read(root/path, 65536)) == digest, f"frozen source drift: {path}")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "missing verified module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_helpers(bundle, reuse):
    check_pins(bundle, FIXTURE_PINS)
    check_pins(reuse, REUSE_PINS)
    # Absolute, verified imports only. audit_emitted_ir lazily imports probe.py.
    sys.path.insert(0, str(reuse))
    old = load("b2_old_receipt", reuse/"verify_fixture.py")
    runner = load("b2_old_runner", reuse/"validate.py")
    literal = load("b2_literals", bundle/"verify_b2.py")
    return old, runner, literal


def bound_receipt(old, raw):
    require(old.TITLE == OLD_TITLE, "unexpected original receipt selector")
    # Only the test identity changes. The complete proven receipt predicate
    # remains untouched; restore the original in finally, including rejection.
    old.TITLE = B2_TITLE
    try:
        result = old.verify_native_receipt(raw)
    finally:
        old.TITLE = OLD_TITLE
    require(result["status"] == "MATCHED_NATIVE_RECEIPT_FIELDS_NOT_PROVENANCE"
            and result["source_coverage_gate"] == COVERAGE_GATE
            and result["test"] in (B2_TITLE, "blood.rewrite."+B2_TITLE),
            "receipt selector/result drift")
    return result


def job_identity():
    require(os.environ.get("GITHUB_REPOSITORY") == "fegome90-cmd/compilador_clinico", "wrong repository")
    require(os.environ.get("GITHUB_RUN_ATTEMPT") == "1", "one initial attempt only")
    head = os.environ.get("EXPECTED_HEAD","")
    base = os.environ.get("BASE","")
    rid = os.environ.get("GITHUB_RUN_ID","")
    job = os.environ.get("GITHUB_JOB","")
    require(re.fullmatch(r"[a-f0-9]{40}",head) and re.fullmatch(r"[a-f0-9]{40}",base)
            and re.fullmatch(r"[1-9][0-9]*",rid) and job=="b2-native-calibration","wrong job identity")
    return {"repo":os.environ["GITHUB_REPOSITORY"],"base":base,"head":head,"run_id":rid,"attempt":1,"job":job}


def write_report(path, value):
    with path.open("xb") as out:
        out.write(json.dumps(value, sort_keys=True, indent=2).encode()+b"\n")


def compiler(root, runner):
    actual = root/"tools/blood"
    digest = runner.elf(actual)
    require(digest == COMPILER_SHA, "compiler executable differs")
    require(read(actual,128*1024*1024)[18:20] == b"\x3e\x00", "not x86_64 ELF")
    return digest


def golden(bundle, old, literal):
    src = read(bundle/"fixture/main.blood",16384)
    transformed = read(bundle/"fixture/expected-rewritten.blood",32768)
    inventory = read(bundle/"fixture/expected-inventory.tsv",16384)
    raw = read(bundle/"fixture/known-answer.json",32768)
    doc = old.strict_json(raw)
    literal.validate(src,transformed,inventory,doc,read(bundle/"source_events_b2_native_tests.blood",32768).decode())
    return doc


def fixture(root,bundle,kind):
    actual = root/(kind+"-fixture")
    desired = {
        "main.blood": "fixture/main.blood" if kind=="original" else "fixture/expected-rewritten.blood",
        "package.blood": "fixture/package.blood" if kind=="original" else "instrumented-package.blood",
    }
    if kind == "instrumented":
        desired["ordered_counter.c"]="ordered_counter.c"
    for path, target in desired.items():
        require(sha(read(actual/path,65536))==FIXTURE_PINS[target],"actual staged fixture differs")
    require({p.name for p in actual.glob("*.blood")} == {"main.blood","package.blood"}, "extra staged Blood source")
    return {k:FIXTURE_PINS[v] for k,v in desired.items()}


def receipt(root,bundle,old):
    test=root/"test-stage/compiler/rewrite/source_events_b2_native_tests.blood"
    test_digest=sha(read(test,32768))
    require(test_digest==FIXTURE_PINS["source_events_b2_native_tests.blood"],"staged pure test differs")
    raw=read(root/"native-receipt.json",1048576)
    return {"status":"SAME_JOB_RECEIPT_FIELDS_ONLY","context":job_identity(),
            "compiler_sha256":COMPILER_SHA,"test_source_sha256":test_digest,
            "native_receipt_fields":bound_receipt(old,raw),"source_coverage_gate":COVERAGE_GATE}


def baseline(root,bundle,old,runner,literal):
    doc=golden(bundle,old,literal)
    pins=fixture(root,bundle,"original")
    compiler_sha=compiler(root,runner)
    binary=root/"original-elf"
    digest=runner.elf(binary)
    work=root/"baseline-work"
    work.mkdir(mode=0o700)
    observed=[]
    for i,c in enumerate(doc["cases"]):
        expected={k:c[k] for k in BEHAVIOR_KEYS}
        result=runner.run_case(binary,c["argv"],work)
        require(result==expected,"original fixture case mismatch")
        observed.append({"case":i,"behavior":result})
    require(runner.elf(binary)==digest and fixture(root,bundle,"original")==pins,"original changed")
    return {"status":"ACTUAL_ORIGINAL_FIXTURE_BEHAVIOR_ONLY","context":job_identity(),"compiler_sha256":compiler_sha,
            "fixture_pins":pins,"original_elf_sha256":digest,"observed":observed,
            "source_coverage_gate":COVERAGE_GATE}


def measure(root,bundle,old,runner,literal,llvm):
    doc=golden(bundle,old,literal)
    ctx=job_identity()
    compiler_sha=compiler(root,runner)
    original=fixture(root,bundle,"original")
    inst=fixture(root,bundle,"instrumented")
    evidence=root/"evidence"
    baseline_raw=read(evidence/"baseline.json",65536)
    b=old.strict_json(baseline_raw)
    original_digest=runner.elf(root/"original-elf")
    inst_binary=root/"instrumented-elf"
    inst_digest=runner.elf(inst_binary)
    require(original_digest!=inst_digest,"expected distinct fixture ELF")
    expected_observed=[{"case":i,"behavior":{k:c[k] for k in BEHAVIOR_KEYS}} for i,c in enumerate(doc["cases"])]
    expected_b={"status":"ACTUAL_ORIGINAL_FIXTURE_BEHAVIOR_ONLY","context":ctx,"compiler_sha256":compiler_sha,
                "fixture_pins":original,"original_elf_sha256":original_digest,"observed":expected_observed,
                "source_coverage_gate":COVERAGE_GATE}
    require(b==expected_b,"inconsistent baseline evidence")
    receipt_raw=read(evidence/"native-receipt-fields.json",65536)
    r=receipt(root,bundle,old)
    require(old.strict_json(receipt_raw)==r,"pure test receipt changed or wrong job")
    witness=runner.audit_emitted_ir(root/"instrumented-ir",llvm)
    work=root/"ordered-case-work"
    work.mkdir(mode=0o700)
    observed=[]
    hit=set()
    for i,c in enumerate(doc["cases"]):
        trace=work/f"trace-{i}"
        expected={k:c[k] for k in BEHAVIOR_KEYS}
        actual=runner.run_case(inst_binary,c["argv"],work,trace)
        require(actual==expected==b["observed"][i]["behavior"],"instrumented behavior mismatch")
        raw=runner.read_regular(trace,8+64*4)
        require(stat.S_IMODE(trace.stat().st_mode)==0o600,"unexpected trace mode")
        ids=runner.exact_trace(raw,c["trace"],set(range(7)))
        hit.update(ids)
        observed.append({"case":i,"behavior":actual,"ordered_events":[doc["labels"][n] for n in ids],
                         "trace_sha256":sha(raw)})
    require(hit==set(range(7)),"fixture outcome union mismatch")
    require(fixture(root,bundle,"original")==original and fixture(root,bundle,"instrumented")==inst
            and compiler(root,runner)==compiler_sha and receipt(root,bundle,old)==r
            and sha(read(evidence/"baseline.json",65536))==sha(baseline_raw)
            and sha(read(evidence/"native-receipt-fields.json",65536))==sha(receipt_raw)
            and runner.elf(root/"original-elf")==original_digest and runner.elf(inst_binary)==inst_digest
            and runner.audit_emitted_ir(root/"instrumented-ir",llvm)==witness,"same-job source/receipt/binary/IR changed")
    return {"status":"B2_NATIVE_FIXED_FIXTURE_ONLY","context":ctx,"compiler_sha256":compiler_sha,
            "original_elf_sha256":original_digest,"instrumented_elf_sha256":inst_digest,
            "original_fixture_pins":original,"instrumented_fixture_pins":inst,
            "baseline_sha256":sha(baseline_raw),"native_receipt_fields":r,
            "observed":observed,"new_fixture_expected_outcomes":7,"new_fixture_observed_outcomes":7,
            "prior_pr32":{"head":PR32,"known_missing":PR32_MISSING,"not_remeasured":True},
            "instrumented_ir_sink_check":witness,"source_coverage_gate":COVERAGE_GATE,
            "clinical_approved":False,"promotion_eligible":False,"binary_distributed":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("baseline","receipt","measure"))
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--reuse",type=Path,required=True)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--llvm",type=Path)
    a=p.parse_args()
    for v in (a.bundle,a.reuse,a.root):
        require(v.is_absolute() and v.resolve(strict=True)==v and v.is_dir(),"noncanonical scratch directory")
    job_identity()
    old,runner,literal=load_helpers(a.bundle,a.reuse)
    compiler(a.root,runner)
    outputs={"baseline":"baseline.json","receipt":"native-receipt-fields.json","measure":"b2-native-result.json"}
    if a.phase=="baseline": result=baseline(a.root,a.bundle,old,runner,literal)
    elif a.phase=="receipt": result=receipt(a.root,a.bundle,old)
    else:
        require(a.llvm is not None,"missing LLVM structural witness")
        result=measure(a.root,a.bundle,old,runner,literal,a.llvm)
    write_report(a.root/"evidence"/outputs[a.phase],result)
    print(json.dumps({"status":result["status"],"source_coverage_gate":COVERAGE_GATE},sort_keys=True))


if __name__=="__main__":
    main()
