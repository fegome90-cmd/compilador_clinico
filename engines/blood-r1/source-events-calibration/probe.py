"""Experimental LLVM IR branch probe. Not a source-coverage gate.

Only trusted, pinned compiler-generated IR in a disposable synthetic job.
No external tool downloads or runtime engine selection. Use an explicit
LLVM shared-library path/version. The resulting IR is test-only.
"""
from __future__ import annotations

import ctypes as C
from dataclasses import dataclass, asdict
from pathlib import Path

P, U, I, Z = C.c_void_p, C.c_uint, C.c_int, C.c_size_t
PP = C.POINTER(P)
HIT = b"__clinical_r1_ir_coverage_hit"
MAX_EDGES = 2_000_000
MAX_IR_BYTES = 128 * 1024 * 1024


class ProbeError(RuntimeError):
    pass


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ProbeError(reason)


class LLVM:
    def __init__(self, path: Path, major: int):
        require(path.is_absolute() and path.is_file(), "explicit LLVM library required")
        self.lib = C.CDLL(str(path))
        uint_p = C.POINTER(U)
        signatures = {
            "GetVersion": (None, uint_p, uint_p, uint_p),
            "ContextCreate": (P,),
            "ContextDispose": (None, P),
            "CreateMemoryBufferWithMemoryRangeCopy": (P, C.c_char_p, Z, C.c_char_p),
            "ParseIRInContext": (I, P, P, PP, PP),
            "DisposeModule": (None, P),
            "DisposeMessage": (None, P),
            "PrintModuleToString": (P, P),
            "VerifyModule": (I, P, I, PP),
            "GetFirstFunction": (P, P),
            "GetNextFunction": (P, P),
            "GetFirstBasicBlock": (P, P),
            "GetNextBasicBlock": (P, P),
            "GetBasicBlockTerminator": (P, P),
            "GetNumSuccessors": (U, P),
            "IsABranchInst": (P, P),
            "IsASwitchInst": (P, P),
            "IsConditional": (I, P),
            "GetCondition": (P, P),
            "GetNumOperands": (I, P),
            "GetOperand": (P, P, U),
            "GetValueName2": (P, P, C.POINTER(Z)),
            "GetDebugLocFilename": (P, P, C.POINTER(U)),
            "GetDebugLocDirectory": (P, P, C.POINTER(U)),
            "GetDebugLocLine": (U, P),
            "GetDebugLocColumn": (U, P),
            "GetNamedFunction": (P, P, C.c_char_p),
            "GetNamedGlobal": (P, P, C.c_char_p),
            "VoidTypeInContext": (P, P),
            "Int32TypeInContext": (P, P),
            "FunctionType": (P, P, PP, U, I),
            "AddFunction": (P, P, C.c_char_p, P),
            "CreateBuilderInContext": (P, P),
            "DisposeBuilder": (None, P),
            "PositionBuilderBefore": (None, P, P),
            "ConstInt": (P, P, C.c_ulonglong, I),
            "BuildSelect": (P, P, P, P, P, C.c_char_p),
            "BuildICmp": (P, P, I, P, P, C.c_char_p),
            "BuildCall2": (P, P, P, P, PP, U, C.c_char_p),
            "InstructionGetDebugLoc": (P, P),
            "InstructionSetDebugLoc": (None, P, P),
        }
        for name, (result, *args) in signatures.items():
            self.bind(name, result, *args)
        ver = [U(), U(), U()]
        self.GetVersion(*(C.byref(x) for x in ver))
        self.version = tuple(x.value for x in ver)
        require(self.version[0] == major, "LLVM major differs")

    def bind(self, name: str, result, *args):
        fun = getattr(self.lib, "LLVM" + name)
        fun.restype, fun.argtypes = result, list(args)
        setattr(self, name, fun)
        return fun

    def name(self, v: int) -> str:
        length = Z()
        value = self.GetValueName2(v, C.byref(length))
        return C.string_at(value, length.value).decode("utf-8") if value else ""

    def debug(self, v: int) -> tuple[str, str, int, int]:
        def get(fn):
            length = U()
            value = fn(v, C.byref(length))
            return C.string_at(value, length.value).decode("utf-8") if value else ""
        return get(self.GetDebugLocDirectory), get(self.GetDebugLocFilename), self.GetDebugLocLine(v), self.GetDebugLocColumn(v)

    def parse(self, context: int, data: bytes, label: str) -> int:
        require(0 < len(data) <= MAX_IR_BYTES, "IR size outside probe bound")
        buffer = self.CreateMemoryBufferWithMemoryRangeCopy(data, len(data), label.encode())
        module, err = P(), P()
        status = self.ParseIRInContext(context, buffer, C.byref(module), C.byref(err))
        if err.value:
            self.DisposeMessage(err)
        require(status == 0 and module.value is not None, "LLVM rejected IR")
        self.verify(module.value)
        return module.value

    def verify(self, module: int) -> None:
        err = P()
        # LLVMReturnStatusAction = 2: never abort caller.
        status = self.VerifyModule(module, 2, C.byref(err))
        detail = C.string_at(err).decode("utf-8", errors="replace") if err.value else ""
        if err.value:
            self.DisposeMessage(err)
        require(status == 0, "LLVM verifier rejected module: " + detail[:512])

    def serialize(self, module: int) -> bytes:
        msg = self.PrintModuleToString(module)
        try:
            return C.string_at(msg)
        finally:
            self.DisposeMessage(msg)


@dataclass(frozen=True)
class Edge:
    id: int
    shard: str
    function: str
    block: int
    kind: str
    outcome: str
    function_file: str | None
    branch_file: str | None
    line: int
    column: int


class Scope:
    def __init__(self, root: Path, files: set[str]):
        self.root = root.resolve()
        require(bool(files), "empty source scope")
        self.files = set(files)
        for path in self.files:
            require(not Path(path).is_absolute() and ".." not in Path(path).parts and path.endswith(".blood"), "invalid scope path")

    def where(self, loc: tuple[str, str, int, int]) -> tuple[str, str | None]:
        directory, filename, _, _ = loc
        if not filename:
            return "unknown", None
        p = Path(filename)
        if not p.is_absolute():
            base = Path(directory) if directory else self.root
            if not base.is_absolute():
                base = self.root / base
            p = base / p
        p = p.resolve()
        try:
            relative = p.relative_to(self.root).as_posix()
        except ValueError:
            return "external", None
        return ("app", relative) if relative in self.files else ("unknown", relative)


class Instrument:
    def __init__(self, llvm: LLVM, scope: Scope):
        self.llvm, self.scope = llvm, scope
        self.edges: list[Edge] = []
        self.unknown: list[dict] = []
        self.external_sites = 0
        self.seen_sources: set[str] = set()
        self.shards: set[str] = set()

    def add(self, label: str, fn: str, block: int, kind: str, outcome: str,
            ffile: str | None, bfile: str | None, line: int, column: int) -> int:
        require(len(self.edges) < MAX_EDGES, "coverage edge inventory exceeds limit")
        edge = Edge(len(self.edges), label, fn, block, kind, outcome, ffile, bfile, line, column)
        self.edges.append(edge)
        return edge.id

    def apply(self, context: int, module: int, label: str) -> None:
        l = self.llvm
        require(label not in self.shards, "duplicate shard")
        self.shards.add(label)
        require(not l.GetNamedFunction(module, HIT) and not l.GetNamedGlobal(module, HIT), "coverage callback symbol conflict")
        i32 = l.Int32TypeInContext(context)
        hit_type = l.FunctionType(l.VoidTypeInContext(context), (P * 1)(i32), 1, 0)
        builder = l.CreateBuilderInContext(context)
        hit = l.AddFunction(module, HIT, hit_type)
        try:
            fn = l.GetFirstFunction(module)
            while fn:
                fscope, ffile = self.scope.where(l.debug(fn))
                if fscope == "app":
                    self.seen_sources.add(ffile)
                bb = l.GetFirstBasicBlock(fn)
                index = 0
                while bb:
                    term = l.GetBasicBlockTerminator(bb)
                    require(bool(term), "LLVM block without terminator")
                    count = l.GetNumSuccessors(term)
                    if count > 1:
                        loc = l.debug(term)
                        bscope, bfile = self.scope.where(loc)
                        if bscope == "app":
                            self.seen_sources.add(bfile)
                        identity = {"shard": label, "function": l.name(fn), "block": index,
                                    "function_file": ffile, "branch_file": bfile,
                                    "line": loc[2], "column": loc[3], "successors": count}
                        if fscope == "app" or bscope == "app":
                            if bscope != "app" or loc[2] == 0:
                                self.unknown.append({**identity, "reason": "application branch lacks exact source location"})
                            self.instrument_term(builder, term, hit_type, hit, i32, count, identity)
                        elif fscope == "external" and bscope in ("external", "unknown") and bfile is None:
                            # Missing terminator location in a known external function is not
                            # evidence of app logic; preserve an external-site count.
                            self.external_sites += 1
                        else:
                            self.unknown.append({**identity, "reason": "unattributed decision"})
                    bb, index = l.GetNextBasicBlock(bb), index + 1
                fn = l.GetNextFunction(fn)
        finally:
            l.DisposeBuilder(builder)
        l.verify(module)

    def instrument_term(self, builder, term, hit_type, hit, i32, count, ident):
        l = self.llvm
        l.PositionBuilderBefore(builder, term)
        def edge(kind, outcome):
            return l.ConstInt(i32, self.add(
                ident["shard"], ident["function"], ident["block"], kind, outcome,
                ident["function_file"], ident["branch_file"], ident["line"], ident["column"]
            ), 0)
        if l.IsABranchInst(term) and l.IsConditional(term):
            require(count == 2, "unexpected conditional branch layout")
            yes, no = edge("br", "true"), edge("br", "false")
            selected = l.BuildSelect(builder, l.GetCondition(term), yes, no, b"r1cov.edge")
        elif l.IsASwitchInst(term):
            require(l.GetNumOperands(term) == count * 2, "unexpected switch operand layout")
            selected = edge("switch", "default")
            # LLVM SwitchInst operands: condition, default, (case constant, destination)*.
            cond = l.GetOperand(term, 0)
            for idx in range(1, count):
                case = l.GetOperand(term, idx * 2)
                require(bool(case), "missing switch constant")
                arm = edge("switch", f"case-{idx}")
                matches = l.BuildICmp(builder, 32, cond, case, b"r1cov.match")  # LLVMIntEQ
                selected = l.BuildSelect(builder, matches, arm, selected, b"r1cov.edge")
        else:
            self.unknown.append({**ident, "reason": "unsupported multi-successor terminator"})
            return
        call = l.BuildCall2(builder, hit_type, hit, (P * 1)(selected), 1, b"")
        debug = l.InstructionGetDebugLoc(term)
        if debug:
            l.InstructionSetDebugLoc(call, debug)

    def report(self, hits: set[int]) -> dict:
        require(all(type(i) is int and 0 <= i < len(self.edges) for i in hits), "unknown edge ID")
        missed = self.scope.files - self.seen_sources
        return {
            "metric": "EMITTED_IR_CONDITIONAL_OUTCOMES",
            "source_coverage_gate": "BLOCKED_UNVERIFIED_SOURCE_MAPPING",
            "llvm_version": list(self.llvm.version),
            "shards": sorted(self.shards),
            "measured": len(hits), "denominator": len(self.edges),
            "ir_percent": 100 * len(hits) / len(self.edges) if self.edges else None,
            "not_observed_source_files": sorted(missed),
            "external_decision_sites": self.external_sites,
            "unattributed_sites": self.unknown,
            "uncovered": [asdict(e) for e in self.edges if e.id not in hits],
            "edges": [asdict(e) for e in self.edges],
        }
