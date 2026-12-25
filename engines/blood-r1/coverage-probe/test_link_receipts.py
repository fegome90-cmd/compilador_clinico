"""Boundary regressions: synthetic receipts only, no clinical or IR execution."""
from __future__ import annotations

import copy
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import subprocess
from unittest import mock

import collect
import link_probe
import prepare
import receipts as evidence
from probe import ProbeError
import artifact
import test_artifact

ENV = {
    "GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"pull_request",
    "GITHUB_REPOSITORY":evidence.REPO,"GITHUB_HEAD_REF":evidence.BRANCH,
    "GITHUB_JOB":evidence.JOB,"GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1",
    "R1_COV_REVIEWED_HEAD":"a"*40,"R1_COV_JOB_NONCE":"b"*32
}
SHARD = "0000-app.ll"
MANIFEST = b"0000-app.ll 3 aa\n"
BASE = b"abc"
INSTRUMENTED = b"def"


def fixture(job: dict) -> dict:
    edges = [
        {"id":0,"shard":SHARD,"function":"fixture","block":0,"kind":"br","outcome":"true",
         "function_file":"main.blood","branch_file":"main.blood","line":2,"column":3},
        {"id":1,"shard":SHARD,"function":"fixture","block":0,"kind":"br","outcome":"false",
         "function_file":"main.blood","branch_file":"main.blood","line":2,"column":3},
    ]
    return {
        "metric":evidence.METRIC,"source_coverage_gate":evidence.SOURCE_GATE,"llvm_version":[18,1,3],
        "shards":[SHARD],"measured":0,"denominator":2,"ir_percent":0.0,
        "not_observed_source_files":sorted(evidence.SOURCE_FILES-{"main.blood"}),
        "external_decision_sites":0,"unattributed_sites":[],"uncovered":copy.deepcopy(edges),"edges":edges,
        "source_manifest_sha256":evidence.SOURCE_MANIFEST,"reviewed_source_commit":evidence.SOURCE_COMMIT,
        "source_paths":sorted(evidence.SOURCE_FILES),"excluded_paths":{"boundary_tests.blood":"test-only","package.blood":"package declaration"},
        "upstream_manifest_sha256":evidence.sha(MANIFEST),"upstream_bootstrap_sha256":evidence.BOOTSTRAP,
        "shard_receipts":[{"path":SHARD,"base_bytes":len(BASE),"base_sha256":evidence.sha(BASE),
                           "instrumented_bytes":len(INSTRUMENTED),"instrumented_sha256":evidence.sha(INSTRUMENTED)}],
        "export_provenance":evidence.export_record(job,"c"*64),
        "export_files":[{"path":SHARD,"bytes":len(BASE),"sha256":evidence.sha(BASE)},
                        {"path":"MANIFEST.txt","bytes":len(MANIFEST),"sha256":evidence.sha(MANIFEST)},
                        {"path":"bootstrap.sh","bytes":1384,"sha256":evidence.BOOTSTRAP}]
    }


class ReceiptBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, ENV, clear=True)
        self.env.start()
        self.temp = tempfile.TemporaryDirectory(prefix="r1-link-receipt-fixture-")
        self.root = Path(self.temp.name)
        self.job = evidence.job_context()
        self.inv = fixture(self.job)
        self.raw = evidence.canonical(self.inv)
        self.counter = (Path(__file__).parent/"counter.c").read_bytes()
        self.native = test_artifact.synthetic_elf()
        self.changed = self.native[:-1]+bytes([self.native[-1] ^ 1])
        self.record = evidence.canonical(evidence.link_record(self.raw,self.inv,self.changed,self.counter,self.job))

    def tearDown(self):
        self.temp.cleanup()
        self.env.stop()

    def test_exact_linked_pair_accepted_without_source_pass(self):
        result = evidence.verify_link(self.record,evidence.sha(self.record),self.raw,self.changed,self.counter,self.job)
        self.assertEqual(result["denominator"],2)
        self.assertEqual(result["source_coverage_gate"],evidence.SOURCE_GATE)
        self.assertEqual(result["edges"],self.inv["edges"])

    def test_mixed_same_count_inventory_or_binary_or_job_rejected_before_spawn(self):
        inv_b = copy.deepcopy(self.inv)
        for k in ("edges","uncovered"):
            for edge in inv_b[k]: edge["function"] = "different"
        raw_b = evidence.canonical(inv_b)
        self.assertEqual(evidence.inventory(raw_b,evidence.sha(raw_b),self.job)["denominator"],2)
        for raw,binary,job in ((raw_b,self.changed,self.job),
                               (self.raw,self.changed+b"x",self.job),
                               (self.raw,self.changed,{**self.job,"job_nonce":"d"*32})):
            with mock.patch("subprocess.Popen",side_effect=AssertionError("unexpected process spawn")):
                with self.assertRaises(ProbeError):
                    evidence.verify_link(self.record,evidence.sha(self.record),raw,binary,self.counter,job)

    def test_strict_bool_unknown_metric_and_duplicate_nonfinite_inventory_refused(self):
        for name, value in (("metric","UNBOUND_METRIC"),("denominator",True),("measured",False)):
            mutant = copy.deepcopy(self.inv); mutant[name] = value
            raw = evidence.canonical(mutant)
            with self.assertRaises(ProbeError):
                evidence.inventory(raw,evidence.sha(raw),self.job)
        mutant=copy.deepcopy(self.inv)
        mutant["edges"][1]["id"] = True
        mutant["uncovered"][1]["id"] = True
        raw=evidence.canonical(mutant)
        with self.assertRaises(ProbeError):
            evidence.inventory(raw,evidence.sha(raw),self.job)
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e999}'):
            with self.assertRaises(ProbeError):
                evidence.strict_json(raw)

    def test_tampered_receipt_even_if_rehashed_is_not_canonical_binding(self):
        mutant = json.loads(self.record)
        mutant["metric"] = "UNBOUND_METRIC"
        tampered = evidence.canonical(mutant)
        for digest in (evidence.sha(self.record),evidence.sha(tampered)):
            with self.assertRaises(ProbeError):
                evidence.verify_link(tampered,digest,self.raw,self.changed,self.counter,self.job)
        mutant = json.loads(self.record)
        mutant["job"]["run"] = "456"
        tampered = evidence.canonical(mutant)
        with self.assertRaises(ProbeError):
            evidence.verify_link(tampered,evidence.sha(tampered),self.raw,self.changed,self.counter,self.job)

    def test_collector_rejects_mixed_files_before_corpus_or_any_subprocess(self):
        canonical, binary, inv_path, receipt = (self.root/"ref",self.root/"new",self.root/"inventory.json",self.root/"receipt.json")
        canonical.write_bytes(self.native); canonical.chmod(0o500)
        binary.write_bytes(self.changed); binary.chmod(0o500)
        inv_path.write_bytes(self.raw);receipt.write_bytes(self.record)
        report=self.root/"report.json"
        arguments=["collect.py","--candidate",str(canonical),"--instrumented",str(binary),"--inventory",str(inv_path),
                   "--link-receipt",str(receipt),"--expected-link-receipt-sha256",evidence.sha(self.record),"--report",str(report)]
        mutant=copy.deepcopy(self.inv)
        for key in ("edges","uncovered"):
            mutant[key][0]["function"] = "different"
            mutant[key][1]["function"] = "different"
        # Same denominator; both fixtures valid but do not share a link receipt.
        raw_b=evidence.canonical(mutant)
        self.assertEqual(evidence.inventory(raw_b,evidence.sha(raw_b),self.job)["denominator"],2)
        invalid_bool = copy.deepcopy(self.inv)
        invalid_bool["edges"][1]["id"] = True
        invalid_bool["uncovered"][1]["id"] = True
        invalid_metric = copy.deepcopy(self.inv)
        invalid_metric["metric"] = "UNBOUND_METRIC"
        scenarios = [(raw_b,self.changed,self.record),(self.raw,self.changed+b"x",self.record)]
        for invalid in (invalid_bool,invalid_metric):
            raw = evidence.canonical(invalid)
            # An attacker supplies a freshly hashed receipt too; closed schema
            # must reject before a process even when the hash matches itself.
            receipt_bad=evidence.canonical(evidence.link_record(raw,invalid,self.changed,self.counter,self.job))
            scenarios.append((raw,self.changed,receipt_bad))
        for raw,changed,current_receipt in scenarios:
            inv_path.write_bytes(raw)
            binary.chmod(0o700)
            binary.write_bytes(changed)
            binary.chmod(0o500)
            receipt.write_bytes(current_receipt)
            arguments[arguments.index("--expected-link-receipt-sha256")+1] = evidence.sha(current_receipt)
            with mock.patch("sys.argv",arguments), mock.patch.object(artifact,"PROVEN_BINARY_SHA256",artifact.sha256(self.native)), \
                 mock.patch.object(artifact,"verify_sources"),mock.patch("subprocess.Popen",side_effect=AssertionError("unexpected process")), \
                 mock.patch.object(collect.corpus,"run_case",side_effect=AssertionError("corpus ran")):
                with self.assertRaises(ProbeError):
                    collect.main()
            self.assertFalse(report.exists())

    def test_link_rejects_tampered_bootstrap_before_subprocess_or_output(self):
        raw,prepared=self.root/"raw",self.root/"prepared"
        raw.mkdir();prepared.mkdir()
        (raw/"MANIFEST.txt").write_bytes(MANIFEST)
        (raw/"bootstrap.sh").write_bytes(b"x"*1384)
        (raw/SHARD).write_bytes(BASE)
        (prepared/SHARD).write_bytes(INSTRUMENTED)
        (prepared/"inventory.json").write_bytes(self.raw)
        work=self.root/"work"
        args=["link.py","--ir",str(raw),"--instrumented-shards",str(prepared),
              "--expected-inventory-sha256",evidence.sha(self.raw),"--work-dir",str(work),"--clang","/usr/bin/cc"]
        with mock.patch("sys.argv",args),mock.patch.object(artifact,"verify_sources"), \
             mock.patch("subprocess.Popen",side_effect=AssertionError("unexpected process")):
            with self.assertRaisesRegex(ProbeError,"bootstrap"):
                link_probe.main()
        self.assertFalse(work.exists())

    def test_prepare_uses_only_the_pinned_plain_ir_export_flags(self):
        # Command boundary test against the pinned upstream parser L626-637;
        # the compiler process is mocked, not a second real compiler proof.
        compiler = self.root / "synthetic-compiler"
        compiler.write_bytes(self.native)
        compiler.chmod(0o500)
        raw, output = self.root/"fresh-ir",self.root/"fresh-instrumented"
        argv = ["prepare.py","--ir",str(raw),"--output",str(output),
                "--llvm-library","/not-loaded","--llvm-major","18",
                "--blood",str(compiler),"--expected-blood-sha256",artifact.sha256(self.native),
                "--clang","/usr/bin/cc"]
        expected = [[str(compiler),"--version"],
                    [str(compiler),"build","--emit","ir","--symbols","-o",str(raw)]]
        calls = []
        def run(command, **kwargs):
            calls.append(command)
            self.assertEqual(command,expected[len(calls)-1])
            return subprocess.CompletedProcess(command,0,stdout=b"blood 0.0.23\\n")
        def build_inventory(llvm, ir, target, provenance):
            self.assertEqual(ir,raw)
            self.assertEqual(provenance["export_args"],["build","--emit","ir","--symbols"])
            self.assertEqual(provenance["compiler_binary_sha256"],artifact.sha256(self.native))
            inv=fixture(self.job);inv["export_provenance"]=provenance
            target.mkdir(mode=0o700)
            data=evidence.canonical(inv)
            path=target/"inventory.json";path.write_bytes(data)
            return {"inventory_path":str(path),"inventory_sha256":evidence.sha(data)}
        with mock.patch("sys.argv",argv), mock.patch.object(artifact,"verify_sources"), \
             mock.patch.object(prepare,"LLVM"), mock.patch.object(prepare,"prepare",side_effect=build_inventory), \
             mock.patch("subprocess.run",side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(prepare.main(),0)
        self.assertEqual(calls,expected)

    def test_prepare_rejects_preexisting_arbitrary_export_and_job(self):
        raw=self.root/"raw"; raw.mkdir()
        output=self.root/"new"
        args=["prepare.py","--ir",str(raw),"--output",str(output),"--llvm-library","/missing",
              "--llvm-major","18","--blood","/missing","--expected-blood-sha256","a"*64,"--clang","/usr/bin/cc"]
        with mock.patch("sys.argv",args),mock.patch.object(artifact,"verify_sources"), \
             mock.patch("subprocess.Popen",side_effect=AssertionError("unexpected process")):
            self.assertEqual(prepare.main(),2)
        self.assertFalse(output.exists())
        with mock.patch.dict(os.environ,{"GITHUB_JOB":"different-job"}):
            with self.assertRaises(ProbeError):
                evidence.job_context()

if __name__ == "__main__":
    unittest.main(verbosity=2)
