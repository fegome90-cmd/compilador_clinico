"""Actual LLVM IR instrumentation calibration; uses only synthetic trusted IR."""
from __future__ import annotations

import ctypes as C
import os
from pathlib import Path
import tempfile
import unittest
import subprocess

from probe import LLVM, Instrument, Scope, ProbeError, P, I, U, PP, HIT

# Deliberately small manually constructed CFG: two conditional outcomes,
# three switch outcomes, independent returns. No Blood runtime or inputs.
IR = r"""
define i32 @choose(i32 %x) !dbg !4 {
entry:
  %neg = icmp slt i32 %x, 0, !dbg !8
  br i1 %neg, label %negative, label %dispatch, !dbg !8
negative:
  ret i32 -1, !dbg !9
dispatch:
  switch i32 %x, label %other [
    i32 0, label %zero
    i32 1, label %one
  ], !dbg !10
zero:
  ret i32 20, !dbg !11
one:
  ret i32 30, !dbg !12
other:
  ret i32 40, !dbg !13
}
!llvm.dbg.cu = !{!0}
!llvm.module.flags = !{!2, !3}
!0 = distinct !DICompileUnit(language: DW_LANG_C, file: !1, producer: "synthetic-coverage-calibration", isOptimized: false, runtimeVersion: 0, emissionKind: LineTablesOnly)
!1 = !DIFile(filename: "fixture.blood", directory: "ROOT_PATH")
!2 = !{i32 2, !"Debug Info Version", i32 3}
!3 = !{i32 2, !"Dwarf Version", i32 4}
!4 = distinct !DISubprogram(name: "choose", linkageName: "choose", scope: !1, file: !1, line: 1, type: !5, scopeLine: 1, spFlags: DISPFlagDefinition, unit: !0)
!5 = !DISubroutineType(types: !6)
!6 = !{}
!8 = !DILocation(line: 2, column: 3, scope: !4)
!9 = !DILocation(line: 3, column: 3, scope: !4)
!10 = !DILocation(line: 4, column: 3, scope: !4)
!11 = !DILocation(line: 5, column: 3, scope: !4)
!12 = !DILocation(line: 6, column: 3, scope: !4)
!13 = !DILocation(line: 7, column: 3, scope: !4)
"""
NO_METADATA = b"""
define i32 @orphan(i1 %x) {
entry:
  br i1 %x, label %yes, label %no
yes:
  ret i32 1
no:
  ret i32 0
}
"""

class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path, major = os.environ.get("R1_COV_LLVM_LIBRARY"), os.environ.get("R1_COV_LLVM_MAJOR")
        if not path or not major:
            raise RuntimeError("explicit R1_COV_LLVM_LIBRARY and R1_COV_LLVM_MAJOR required")
        cls.l = LLVM(Path(path), int(major))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="r1-cov-fixture-")
        self.root = Path(self.temp.name)
        self.context = self.l.ContextCreate()
        self.module = None

    def tearDown(self):
        if self.module:
            self.l.DisposeModule(self.module)
        self.l.ContextDispose(self.context)
        self.temp.cleanup()

    def synthetic(self):
        raw = IR.replace("ROOT_PATH", str(self.root)).encode()
        self.module = self.l.parse(self.context, raw, "fixture")
        meter = Instrument(self.l, Scope(self.root, {"fixture.blood"}))
        meter.apply(self.context, self.module, "fixture.ll")
        return meter

    def test_native_machine_code_observes_exact_conditional_and_switch_outcomes(self):
        meter = self.synthetic()
        l = self.l
        for func in ("LinkInMCJIT", "InitializeX86TargetInfo", "InitializeX86Target",
                     "InitializeX86TargetMC", "InitializeX86AsmPrinter"):
            l.bind(func, None)()
        l.bind("AddSymbol", None, C.c_char_p, P)
        l.bind("CreateExecutionEngineForModule", I, PP, P, PP)
        l.bind("GetFunctionAddress", C.c_uint64, P, C.c_char_p)
        l.bind("DisposeExecutionEngine", None, P)
        hits: list[int] = []
        callback = C.CFUNCTYPE(None, U)(lambda edge: hits.append(edge))
        l.AddSymbol(HIT, C.cast(callback, P))
        engine, err = P(), P()
        status = l.CreateExecutionEngineForModule(C.byref(engine), self.module, C.byref(err))
        if err.value:
            l.DisposeMessage(err)
        self.assertEqual(status, 0)
        self.module = None  # Engine now owns the module.
        try:
            addr = l.GetFunctionAddress(engine, b"choose")
            self.assertNotEqual(addr, 0)
            run = C.CFUNCTYPE(I, I)(addr)
            self.assertEqual([run(-7), run(0)], [-1, 20])
            self.assertEqual(hits, [0, 1, 3])
            partial = meter.report(set(hits))
            self.assertEqual((partial["measured"], partial["denominator"], partial["ir_percent"]), (3, 5, 60.0))
            self.assertEqual([(x["kind"], x["outcome"], x["line"]) for x in partial["uncovered"]],
                             [("switch", "default", 4), ("switch", "case-2", 4)])
            self.assertEqual([run(1), run(9)], [30, 40])
            self.assertEqual(hits, [0, 1, 3, 1, 4, 1, 2])
            full = meter.report(set(hits))
            self.assertEqual((full["measured"], full["denominator"], full["ir_percent"]), (5, 5, 100.0))
            self.assertFalse(full["uncovered"])
            self.assertFalse(full["not_observed_source_files"])
            self.assertEqual(full["source_coverage_gate"], "BLOCKED_UNVERIFIED_SOURCE_MAPPING")
        finally:
            l.DisposeExecutionEngine(engine)

    def test_compiled_object_with_real_counter_and_native_returns(self):
        meter = self.synthetic()
        l = self.l
        for func in ("InitializeX86TargetInfo", "InitializeX86Target", "InitializeX86TargetMC", "InitializeX86AsmPrinter"):
            l.bind(func, None)()
        l.bind("GetDefaultTargetTriple", P)
        l.bind("GetTargetFromTriple", I, C.c_char_p, PP, PP)
        l.bind("CreateTargetMachine", P, P, C.c_char_p, C.c_char_p, C.c_char_p, I, I, I)
        l.bind("DisposeTargetMachine", None, P)
        l.bind("SetTarget", None, P, C.c_char_p)
        l.bind("CreateTargetDataLayout", P, P)
        l.bind("SetModuleDataLayout", None, P, P)
        l.bind("DisposeTargetData", None, P)
        l.bind("TargetMachineEmitToFile", I, P, P, C.c_char_p, I, PP)
        triple_ptr = l.GetDefaultTargetTriple()
        triple = C.string_at(triple_ptr)
        l.DisposeMessage(triple_ptr)
        target, err = P(), P()
        result = l.GetTargetFromTriple(triple, C.byref(target), C.byref(err))
        if err.value:
            l.DisposeMessage(err)
        self.assertEqual(result, 0)
        machine = l.CreateTargetMachine(target, triple, b"generic", b"", 0, 2, 0)
        self.assertTrue(machine)
        obj = self.root / "fixture.o"
        try:
            l.SetTarget(self.module, triple)
            layout = l.CreateTargetDataLayout(machine)
            l.SetModuleDataLayout(self.module, layout)
            l.DisposeTargetData(layout)
            err = P()
            result = l.TargetMachineEmitToFile(machine, self.module, os.fsencode(obj), 1, C.byref(err))
            if err.value:
                l.DisposeMessage(err)
            self.assertEqual(result, 0)
        finally:
            l.DisposeTargetMachine(machine)
        source = self.root / "driver.c"
        source.write_text("""extern int choose(int);
int main(int argc, char **argv) {
    if (choose(-7) != -1 || choose(0) != 20) return 88;
    if (argc > 1 && (choose(1) != 30 || choose(9) != 40)) return 89;
    return 0;
}""")
        cc = Path(os.environ["R1_COV_TEST_CC"])
        self.assertTrue(cc.is_absolute() and cc.is_file())
        exe = self.root / "fixture"
        built = subprocess.run([str(cc), "-DR1COV_EDGES=5", str(Path(__file__).parent / "counter.c"),
                                str(source), str(obj), "-o", str(exe)], capture_output=True, timeout=30, check=False)
        self.assertEqual(built.returncode, 0, built.stderr.decode())
        for label, args, expected in (("partial", [], {0,1,3}), ("full", ["all"], {0,1,2,3,4})):
            record = self.root / label
            r = subprocess.run([str(exe), *args], env={"PATH":os.defpath, "R1COV_COUNTER_PATH":str(record)},
                               capture_output=True, timeout=5, check=False)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
            raw = record.read_bytes()
            self.assertEqual(raw[:8], b"R1COV01\n")
            self.assertEqual({i for i,b in enumerate(raw[8:]) if b}, expected)
            self.assertEqual(meter.report(expected)["denominator"], 5)

    def test_unattributed_branches_do_not_disappear_as_source_pass(self):
        self.module = self.l.parse(self.context, NO_METADATA, "orphan")
        meter = Instrument(self.l, Scope(self.root, {"fixture.blood"}))
        meter.apply(self.context, self.module, "orphan.ll")
        r = meter.report(set())
        self.assertEqual(r["denominator"], 0)
        self.assertIsNone(r["ir_percent"])
        self.assertEqual(r["not_observed_source_files"], ["fixture.blood"])
        self.assertEqual(r["unattributed_sites"][0]["reason"], "unattributed decision")
        self.assertEqual(r["source_coverage_gate"], "BLOCKED_UNVERIFIED_SOURCE_MAPPING")

    def test_unknown_hit_and_duplicate_shard_rejected(self):
        meter = self.synthetic()
        with self.assertRaises(ProbeError):
            meter.report({99})
        with self.assertRaises(ProbeError):
            meter.report({True})
        with self.assertRaises(ProbeError):
            meter.apply(self.context, self.module, "fixture.ll")

    def test_no_uninstrumented_branch_receipt_claim(self):
        meter = self.synthetic()
        raw = self.l.serialize(self.module)
        self.assertIn(b"call void @__clinical_r1_ir_coverage_hit", raw)
        self.assertEqual(meter.report(set())["ir_percent"], 0)
        self.assertEqual(len(meter.report(set())["uncovered"]), 5)

if __name__ == "__main__":
    unittest.main(verbosity=2)
