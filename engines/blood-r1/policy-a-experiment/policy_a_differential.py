#!/usr/bin/env python3
"""Private, synthetic-only differential for R1 policy A; not release authority.

Reference-only mode runs exact Python main and draft #30 source. Native mode
requires a separately approved, provenance-verified Linux x86_64 ELF built from
the reviewed Blood v0.0.23 candidate and its expected digest. This harness does
not acquire/build/install an executable, change capabilities, or use a live feed.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

MODE = "NURSING_RECORD_TELEGRAPHIC"
SEED = b'{"terms":["synthetic-veto"]}'
PRIOR = b"previous synthetic document\n"
DUP = b"INPUT_CONTRACT_ERROR: fact_id is duplicated within the compilation"
MAIN = "a0553bece28b0191b1d07253dc53e33edd8b7f06"
A_HEAD = "4ff910bd715a8160b2bda902a986f7aca664c4a4"
PY_BLOBS = {
    "src/clinical_compiler/__init__.py": "6107c4f8a9c2956b022fb2fb53502ec4a135bca9",
    "src/clinical_compiler/adapters/__init__.py": "583442e8072e7f49b12a48787dbafaff8f7adbca",
    "src/clinical_compiler/adapters/_strict_json.py": "32dbf24071d09c53fa53a0d32a7931156b749a77",
    "src/clinical_compiler/adapters/contract.py": "144979972fe941d9c524b6e122ae46b9ec168eb5",
    "src/clinical_compiler/adapters/seed.py": "c9093a225f97da3fa8582a08b87ebca0c7c2c71b",
    "src/clinical_compiler/adapters/structured_feed.py": "2160af249c1d38b54f599363787cc07f6462b65c",
    "src/clinical_compiler/cli.py": "42c48dcf66287630ea5e76b1d445f36519ad2146",
    "src/clinical_compiler/core/__init__.py": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
    "src/clinical_compiler/core/diagnostics.py": "e387f367763d95a712d3e122701e69fb2d2d32f6",
    "src/clinical_compiler/core/ir.py": "e24add788069b6f16d4abc42f1da2afb40a45a65",
    "src/clinical_compiler/core/policy.py": "2e56f7a4a19832e577c1e88d2a8218ebe8997195",
    "src/clinical_compiler/core/types.py": "3df73af7437efd7ef1c6b40c97f27011d2365d88",
    "src/clinical_compiler/linter/__init__.py": "3f83338223d15f399d14ae401571dd090f1321ff",
    "src/clinical_compiler/linter/conformance.py": "1ef3ae9576a9b71951f5a02ed9a598608e56dbf2",
    "src/clinical_compiler/passes/__init__.py": "37a38f92063aa96e4546e05e1e78a1bd6353b4b4",
    "src/clinical_compiler/passes/admissibility.py": "d3ff83ad3008a555a962e69228f65bef69e55b24",
    "src/clinical_compiler/passes/document_selection.py": "baa2662033a28cf10019420584b1010aaa91524c",
    "src/clinical_compiler/passes/input_validation.py": "2c9415989bf255f80642bf14ece2400e19197f99",
    "src/clinical_compiler/passes/semantic_normalization.py": "d7450aa7aae25a7d73e3b1281254244935f49132",
    "src/clinical_compiler/pipeline.py": "d35748f835be2261c1a96cdcdb59441a887a762f",
    "src/clinical_compiler/pipeline_types.py": "8171eb166f1dbbdc16ca792e2add15a52eef9602",
    "src/clinical_compiler/renderers/__init__.py": "615fe8f12c4ffae858f1ae128aa543ee227dde6b",
    "src/clinical_compiler/renderers/deterministic.py": "b4911d73ebe46e09feb3ec351dff22d7a5506a60"
}
A_BLOB = "cd60bec71e9bbc792d9bbaa8a5bf16dc610522c9"
PATH_VALIDATION = "src/clinical_compiler/passes/input_validation.py"
FC = "synthetic-fc"
TA = "synthetic-ta"
NORMAL_TEXT = b"FC: 70 [present] [monitor synthetic-a]\nTA: 118/77 [present] [monitor synthetic-b]\n"

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def row(fact: str, field: str, value: object, source: str = "synthetic-a",
        kind: str = "monitor", certainty: str | None = None,
        *, ascii: bool = True, sort_keys: bool = False) -> bytes:
    d = {"fact_id": fact, "field_id": field, "raw_value": value,
         "provenance": {"source_kind": kind, "source_ref": source}}
    if certainty is not None:
        d["source_asserted_certainty"] = certainty
    return (json.dumps(d, ensure_ascii=ascii, sort_keys=sort_keys) + "\n").encode()

@dataclass(frozen=True)
class Case:
    name: str
    data: bytes
    code: int
    codes: tuple[str, ...]
    duplicates: int = 0
    unchanged: bool = False  # compare current A with pre-A reference
    doc: bytes | None = None
    seed: bytes = SEED

def corpus() -> list[Case]:
    fc = row(FC,"FC",70,certainty="confirmed")
    ta = row(TA,"TA","118/77","synthetic-b",certainty="candidate")
    i, t, p, s, v = "INPUT_CONTRACT_ERROR", "TYPE_ERROR", "POLICY_VIOLATION", "DOCUMENT_SELECTION_ERROR", "SEMANTIC_AMBIGUITY_BLOCK"
    cases: list[Case] = []
    for name, second in [
        ("exact-replay",fc),
        ("different-field",row(FC,"TA","118/77",certainty="confirmed")),
        ("different-value",row(FC,"FC",91,certainty="confirmed")),
        ("numeric-equal-but-distinct-type",row(FC,"FC",70.0,certainty="confirmed")),
        ("different-missingness",row(FC,"FC",None,certainty="confirmed")),
        ("different-source-reference",row(FC,"FC",70,"synthetic-c",certainty="confirmed")),
        ("different-source-kind",row(FC,"FC",70,kind="lab",certainty="confirmed")),
        ("different-certainty",row(FC,"FC",70,certainty="candidate")),
        ("reordered-json-keys",row(FC,"FC",70,certainty="confirmed",sort_keys=True)),
        ("escaped-decoded-id",fc.replace(b"synthetic-fc",b"synthetic-\\u0066c")),
        ]:
        for order,(a,b) in enumerate(((fc,second),(second,fc))):
            cases.append(Case(f"{name}-{order}",a+b+ta,3,(i,i),2))
    cases.extend([
        Case("triple-valid",fc+fc+ta+fc,3,(i,i,i),3),
        Case("two-duplicate-groups",fc+ta+fc+ta,3,(i,i,i,i,s),4),
        Case("all-duplicate-no-survivor",fc+fc,3,(i,i,s),2),
        Case("same-id-invalid-bool",fc+row(FC,"FC",True)+ta,4,(t,),0,True),
        Case("same-id-invalid-type",row(FC,"FC","70")+fc+ta,4,(t,),0,True),
        Case("same-id-invalid-field",row(FC,"OTHER",70)+fc+ta,3,(i,),0,True),
    ])
    # Errors from adapter, identity, policy and selection stay ordered.
    malformed = row(FC,"FC",True)
    second = row(FC,"FC",70.0,certainty="candidate")
    veto = row("synthetic-veto-id","TA","synthetic-veto","synthetic-b",certainty="likely")
    for n, perm in enumerate(itertools.permutations((fc,second,malformed,veto))):
        cases.append(Case(f"mixed-errors-perm-{n:02}",b"".join(perm),3,(t,i,i,p,s),2))
    # Unicode identity is decoded codepoint, not normalized or repr-based.
    w = row("id-ñ","FC",70,ascii=False)
    escaped = row("id-ñ","FC",70)
    assert w != escaped
    u = row("id-\U0001f600","FC",70,ascii=False)
    ue = row("id-\U0001f600","FC",70)
    assert u != ue
    lone = row("id-\ud800\n","FC",70,certainty="confirmed")
    for name,a,b in [("unicode-literal-escape",w,escaped),
                     ("supplementary-literal-escape",u,ue),
                     ("lone-surrogate-control",lone,lone)]:
        cases.append(Case(name,a+b+ta,3,(i,i),2))
    cases.extend([
        Case("unique-basic-first",fc+ta,0,(),0,True,NORMAL_TEXT),
        Case("unique-basic-other-compilation",fc+ta,0,(),0,True,NORMAL_TEXT),
        Case("unique-reverse-order",ta+fc,0,(),0,True,NORMAL_TEXT),
        Case("unique-case-sensitive",fc+row("synthetic-FC","FC",70)+ta,0,(),0,True),
        Case("unique-trailing-space",fc+row("synthetic-fc ","FC",70)+ta,0,(),0,True),
        Case("unique-nfc-nfd",row("id-ñ","FC",70)+row("id-n\u0303","FC",70)+ta,0,(),0,True),
        Case("unique-numeric-corroboration",fc+row("synthetic-second","FC",70.0,"synthetic-c","lab")+ta,0,(),0,True),
        Case("unique-real-conflict",fc+row("synthetic-second","FC",91,"synthetic-c","lab")+ta,5,(v,v),0,True),
        Case("unique-policy-veto",fc+veto,6,(p,),0,True),
        Case("bad-seed-precedes-compile",fc+fc+ta,2,("UNRESOLVED_POLICY",),0,True,seed=b'{"terms":[]}'),
    ])
    assert len(cases) == len({c.name for c in cases})
    return cases

def verify_source(root: Path, variant: str) -> None:
    expected = dict(PY_BLOBS)
    if variant == "a":
        expected[PATH_VALIDATION] = A_BLOB
    found = {p.relative_to(root).as_posix(): p
             for p in (root/"src/clinical_compiler").rglob("*.py")}
    assert set(found) == set(expected), ("oracle path set differs", variant)
    for rel, expected_sha in expected.items():
        assert blob(found[rel].read_bytes()) == expected_sha, f"oracle source drift: {variant}:{rel}"

@dataclass(frozen=True)
class Obs:
    rc: int
    stdout: bytes
    stderr: bytes
    after: bytes | None
    unchanged_metadata: bool
    residual: tuple[str,...]
    def comparison(self):
        return (self.rc,self.stdout,self.stderr,self.after,self.unchanged_metadata,self.residual)
    def summary(self):
        return {"rc": self.rc, "stdout_sha256": sha(self.stdout), "stderr_sha256": sha(self.stderr),
                "destination_sha256": None if self.after is None else sha(self.after),
                "unchanged_metadata": self.unchanged_metadata, "residual": list(self.residual)}

def observe(c: Case, backend: tuple[str,...], root: Path, surface: str) -> Obs:
    root.mkdir(mode=0o700)
    inp,seed,out = root/"input.jsonl",root/"seed.json",root/"record.txt"
    inp.write_bytes(c.data)
    seed.write_bytes(c.seed)
    if surface == "existing": out.write_bytes(PRIOR)
    before = out.stat() if surface == "existing" else None
    args = [*backend, "compile", str(inp), "--policy-seed", str(seed)]
    if surface != "stdout": args += ["--output",str(out)]
    env = {"PATH":os.defpath,"HOME":str(root),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
           "PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1","PYTHONHASHSEED":"0"}
    run = subprocess.run(args,env=env,cwd=root,capture_output=True,check=False,timeout=10)
    after = out.read_bytes() if out.is_file() else None
    same = True
    if before is not None and run.returncode != 0:
        same = out.exists() and (out.stat().st_ino,out.stat().st_mtime_ns) == (before.st_ino,before.st_mtime_ns)
    expected = {"input.jsonl","seed.json","record.txt"} if (surface == "existing" or (surface == "absent" and run.returncode == 0)) else {"input.jsonl","seed.json"}
    residual = tuple(sorted({p.name for p in root.iterdir()} ^ expected))
    # Policy-seed errors include the absolute seed path by contract. Normalize ONLY
    # this synthetic root path, never clinical text or any non-path diagnostic.
    stderr = run.stderr
    if c.name == "bad-seed-precedes-compile":
        stderr = stderr.replace(str(root).encode(),b"<synthetic-dir>")
    return Obs(run.returncode,run.stdout,stderr,after,same,residual)

def check(c: Case, obs: dict[str,Obs]) -> None:
    out = obs["stdout"]
    assert out.rc == c.code, (c.name, "rc", out.rc, c.code)
    actual = tuple(line.split(b":",1)[0].decode() for line in out.stderr.splitlines())
    assert actual == c.codes, (c.name,"codes",actual,c.codes)
    assert out.stderr.splitlines().count(DUP) == c.duplicates, (c.name,"duplicate diagnostics")
    if c.code:
        assert out.stdout == b"" and out.after is None, (c.name,"partial stdout/file")
    else:
        assert out.stdout and not out.stderr and out.after is None
        if c.doc is not None: assert out.stdout == c.doc, (c.name,"literal output")
    for surface,v in obs.items():
        assert v.rc==out.rc and v.stderr==out.stderr and not v.residual, (c.name,surface,"inconsistent/leftovers")
        assert v.unchanged_metadata, (c.name,surface,"replaced previous output")
        if surface != "stdout":
            assert not v.stdout, (c.name,surface,"file mode stdout")
            target = out.stdout if c.code == 0 else PRIOR if surface=="existing" else None
            assert v.after == target, (c.name,surface,"publication bytes")

def python_cli(root: Path) -> tuple[str,...]:
    code = "import sys; sys.path.insert(0,sys.argv.pop(1)); from clinical_compiler.cli import main; raise SystemExit(main())"
    return (sys.executable,"-I","-B","-c",code,str(root/"src"))

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--oracle-base",type=Path,required=True)
    ap.add_argument("--oracle-a",type=Path,required=True)
    modes=ap.add_mutually_exclusive_group(required=True)
    modes.add_argument("--reference-only",action="store_true")
    modes.add_argument("--candidate",type=Path)
    ap.add_argument("--candidate-sha256")
    ap.add_argument("--report",type=Path)
    o=ap.parse_args()
    base,a=o.oracle_base.resolve(),o.oracle_a.resolve()
    verify_source(base,"base");verify_source(a,"a")
    backends={"base":python_cli(base),"a":python_cli(a)}
    if o.candidate is not None:
        path=o.candidate.resolve()
        assert o.candidate_sha256 and path.is_file() and os.access(path,os.X_OK), "pre-reviewed executable/digest required"
        data=path.read_bytes()
        assert len(data)>=64 and data[:6]==b"\x7fELF\x02\x01" and data[18:20]==b"\x3e\x00", "native ELF x86_64 required"
        assert sha(data)==o.candidate_sha256, "native binary digest drift"
        backends["native"]=(str(path),)
    cases=corpus()
    report={"python":sys.version,"platform":platform.platform(),"base_commit":MAIN,"a_commit":A_HEAD,
            "native":"NOT_RUN" if o.reference_only else "TECHNICAL_COMPARISON_PENDING",
            "case_count":len(cases),"observations":[],"failures":[],"unique_equal":0,"strict_diagnostic_deltas":0,"base_success_to_a_rejection":0}
    with tempfile.TemporaryDirectory(prefix="native-policy-a-synthetic-") as d:
        root=Path(d)
        for n,c in enumerate(cases):
            obs={}
            for name,argv in backends.items():
                # Base needn't execute a replay twice if not an unchanged control;
                # execute each anyway to record the negative delta, never treat it as expected.
                obs[name]={s:observe(c,argv,root/f"{n:03}-{name}-{s}",s)
                           for s in ("stdout","absent","existing")}
            check(c,obs["a"])
            if c.unchanged:
                check(c,obs["base"])
                assert all(obs["base"][s].comparison()==obs["a"][s].comparison() for s in obs["a"]), (c.name,"base+A drift")
                report["unique_equal"] += 1
            elif c.duplicates and obs["base"]["stdout"].stderr != obs["a"]["stdout"].stderr:
                report["strict_diagnostic_deltas"] += 1
                if obs["base"]["stdout"].rc == 0 and c.code != 0: report["base_success_to_a_rejection"] += 1
            if "native" in obs:
                check(c,obs["native"])
                assert all(obs["native"][s].comparison()==obs["a"][s].comparison() for s in obs["a"]), (c.name,"native!=A")
            report["observations"].append({"case":c.name,"input_sha256":sha(c.data),"expected_rc":c.code,
              "duplicates":c.duplicates,"results":{k:{s:v.summary() for s,v in d.items()} for k,d in obs.items()}})
    report["python_reference"]="PASS"
    if not o.reference_only: report["native"]="PASS_TECHNICAL_CORPUS_ONLY"
    if o.report: o.report.write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="observations"},indent=2))
    return 0
if __name__=="__main__": raise SystemExit(main())
