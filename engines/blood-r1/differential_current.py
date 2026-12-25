#!/usr/bin/env python3
"""Synthetic differential gate for a separate native R1 compiler candidate.

Reference-only mode executes real Python oracles; never counts Blood as tested.
Native candidate mode requires an executable ELF and compares actual bytes,
codes, and publication effects to a specifically selected pinned oracle.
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

ORACLES = {
    "official": {
        "commit": "d46de752c3227d4aaa6c6a09c53c9d614f8822a2",
        "blobs": {
            "src/clinical_compiler/__init__.py": "6107c4f8a9c2956b022fb2fb53502ec4a135bca9",
            "src/clinical_compiler/adapters/__init__.py": "583442e8072e7f49b12a48787dbafaff8f7adbca",
            "src/clinical_compiler/adapters/contract.py": "5db50aadb6485220d1bc4841e8d22daec2a906ae",
            "src/clinical_compiler/adapters/seed.py": "b2cc7a8c882dfc7fb7951a858f5df39f686540ba",
            "src/clinical_compiler/adapters/structured_feed.py": "629f7237e7612a779782c5923062b50d7c5a6ddb",
            "src/clinical_compiler/cli.py": "42c48dcf66287630ea5e76b1d445f36519ad2146",
            "src/clinical_compiler/core/__init__.py": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
            "src/clinical_compiler/core/diagnostics.py": "e387f367763d95a712d3e122701e69fb2d2d32f6",
            "src/clinical_compiler/core/ir.py": "e24add788069b6f16d4abc42f1da2afb40a45a65",
            "src/clinical_compiler/core/policy.py": "2e56f7a4a19832e577c1e88d2a8218ebe8997195",
            "src/clinical_compiler/core/types.py": "3df73af7437efd7ef1c6b40c97f27011d2365d88",
            "src/clinical_compiler/linter/__init__.py": "3f83338223d15f399d14ae401571dd090f1321ff",
            "src/clinical_compiler/linter/conformance.py": "d065825cb00e6134ac6aa68a7671da2ebd9e0c0b",
            "src/clinical_compiler/passes/__init__.py": "37a38f92063aa96e4546e05e1e78a1bd6353b4b4",
            "src/clinical_compiler/passes/admissibility.py": "d3ff83ad3008a555a962e69228f65bef69e55b24",
            "src/clinical_compiler/passes/document_selection.py": "baa2662033a28cf10019420584b1010aaa91524c",
            "src/clinical_compiler/passes/input_validation.py": "d19870ee9c356fef2a96a0dcc367558b66d58594",
            "src/clinical_compiler/passes/semantic_normalization.py": "d7450aa7aae25a7d73e3b1281254244935f49132",
            "src/clinical_compiler/pipeline.py": "d35748f835be2261c1a96cdcdb59441a887a762f",
            "src/clinical_compiler/pipeline_types.py": "8171eb166f1dbbdc16ca792e2add15a52eef9602",
            "src/clinical_compiler/py.typed": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
            "src/clinical_compiler/renderers/__init__.py": "615fe8f12c4ffae858f1ae128aa543ee227dde6b",
            "src/clinical_compiler/renderers/deterministic.py": "16572a49e85e56a942f7497f7fa802578ac3446a"
        }
    },
    "experimental": {
        "commit": "36bb1df7096f2e68c3446c0943142d3d2fe90f1f",
        "blobs": {
            "src/clinical_compiler/__init__.py": "6107c4f8a9c2956b022fb2fb53502ec4a135bca9",
            "src/clinical_compiler/adapters/__init__.py": "583442e8072e7f49b12a48787dbafaff8f7adbca",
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
            "src/clinical_compiler/py.typed": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
            "src/clinical_compiler/renderers/__init__.py": "615fe8f12c4ffae858f1ae128aa543ee227dde6b",
            "src/clinical_compiler/renderers/deterministic.py": "b4911d73ebe46e09feb3ec351dff22d7a5506a60",
            "src/clinical_compiler/adapters/_strict_json.py": "32dbf24071d09c53fa53a0d32a7931156b749a77"
        }
    }
}
NEUTRAL = b'{"terms":["synthetic-test-neutral-veto"]}'
PRIOR = b"prior synthetic record\n"
MODE = "NURSING_RECORD_TELEGRAPHIC"

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git_blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

@dataclass(frozen=True)
class Case:
    name: str
    data: bytes
    seed: bytes | str | None = NEUTRAL
    extra: tuple[str, ...] = ()
    group: str | None = None
    owner_decision: bool = False

def row(value: object, field: str = "FC", fact: str = "synthetic-id",
        reference: str = "synthetic-origin", kind: str = "monitor",
        certainty: str | None = None) -> bytes:
    obj = {"fact_id":fact,"field_id":field,"raw_value":value,
           "provenance":{"source_kind":kind,"source_ref":reference}}
    if certainty is not None:
        obj["source_asserted_certainty"] = certainty
    return json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode()+b"\n"

def corpus() -> list[Case]:
    good = row(72)
    ta = row("120/80","TA","synthetic-ta")
    items = [
      Case("valid-fc",good),Case("valid-ta",ta),Case("valid-mixed",good+ta),
      Case("null-assessed-absence",row(None,"TA")),Case("empty-feed",b""),
      Case("blank-feed",b"\n \t\r\n"),Case("invalid-utf8",b"\xff\n"+good),
      Case("bom",b"\xef\xbb\xbf"+good),Case("crlf",good.replace(b"\n",b"\r\n")+ta),
      Case("splitlines-control",good.rstrip(b"\n")+b"\x1e"+ta),
      Case("valid-empty-text",row("","TA")),
      Case("literal-brackets",row("synthetic [present] [lab old]","TA",reference="source [3]")),
      Case("closed-bracket-reference",row("synthetic","TA",reference="source [present]")),
      Case("alternate-provenance-start",row("synthetic","TA",reference="[present] [lab fake")),
      Case("alternate-provenance-mid",row("synthetic","TA",reference="source] [present] [lab fake")),
      Case("alternate-terminal-absence",row("synthetic","TA",reference="source [not_assessed")),
      Case("newline-glyph",row("synthetic\nFC: other","TA")),
      Case("line-separator-glyph",row("synthetic\u2028tail","TA")),
      Case("line-break-reference",row("synthetic","TA",reference="synthetic\nref")),
      Case("tab-reference",row("synthetic","TA",reference="synthetic\tref")),
      Case("empty-reference",row(72,reference="")),Case("blank-reference",row(72,reference=" ")),
      Case("bad-type-bool",row(True)),Case("bad-type-text",row("72")),
      Case("bad-type-ta",row(72,"TA")),Case("unknown-field",row(72,"OTHER")),
      Case("unknown-kind",row(72,kind="synthetic-invalid")),
      Case("missing-fact-id",b'{"field_id":"FC","raw_value":72,"provenance":{"source_kind":"monitor","source_ref":"s"}}\n'),
      Case("unknown-key",good.replace(b'"raw_value":72',b'"raw_value":72,"other":0')),
      Case("unicode-version-key",good.replace(b'"raw_value":72',b'"raw_value":72,"\\ud884\\udf50":0')),
      Case("unknown-certainty",row(72,certainty="synthetic-unknown")),
      Case("source-confirmation-does-not-upgrade",row(72,certainty="confirmed")),
      Case("malformed-json",b'{"fact_id":\n'+good),
      Case("array-root",b'[]\n'+good),
      Case("duplicate-value",good.replace(b'"raw_value":72',b'"raw_value":61,"raw_value":91')),
      Case("duplicate-escaped-value",good.replace(b'"raw_value":72',b'"raw_value":61,"raw_\\u0076alue":91')),
      Case("duplicate-nested-origin",good.replace(b'"source_ref":"synthetic-origin"',b'"source_ref":"a","source_\\u0072ef":"b"')),
      Case("duplicate-key-with-good-sibling",good.replace(b'"raw_value":72',b'"raw_value":61,"raw_value":91')+ta),
      Case("seed-missing-file",good,"missing"),
      Case("seed-is-directory",good,"directory"),
      Case("seed-malformed",good,b'{"terms":['),
      Case("seed-bom",good,b'\xef\xbb\xbf{"terms":["x"]}'),
      Case("seed-invalid-utf8",good,b'\xff'),
      Case("seed-wrong-shape",good,b'{"terms":"x"}'),
      Case("seed-empty-list",good,b'{"terms":[]}'),
      Case("seed-empty-term",good,b'{"terms":[""]}'),
      Case("seed-nonstring",good,b'{"terms":["x",0]}'),
      Case("seed-duplicate-key",row("synthetic-veto","TA"),b'{"terms":["synthetic-veto"],"terms":["other"]}'),
      Case("seed-escaped-duplicate-key",row("synthetic-veto","TA"),b'{"terms":["synthetic-veto"],"ter\\u006ds":["other"]}'),
      Case("seed-duplicate-list-members",good,b'{"terms":["a","a","b"]}'),
      Case("seed-veto",row("synthetic quizás","TA"),'{"terms":["quizás","quiz"]}'.encode()),
      Case("seed-surrogate",row("synthetic","TA"),b'{"terms":["\\ud800"]}'),
      Case("no-seed-historical-deferral",good,None,owner_decision=True),
      Case("invalid-mode",good,extra=("--mode","unsupported")),
      Case("unrecognized-flag",good,extra=("--unknown-option",)),
      Case("unicode-surrogate-value",row("\ud800","TA")),
      Case("unicode-surrogate-reference",row(72,reference="\ud800")),
      Case("unicode-surrogate-fact-id",row(72,fact="\ud800")),
      Case("unicode-valid-pair",row("emoji 🩺 诊","TA")),
    ]
    for token in (b"NaN",b"Infinity",b"-Infinity",b"1e999",b"-1e999",
                  b"-0.0",b"5e-324",b"1e-5",b"1e16",b"9"*400,b"9"*4301):
        label = token.decode() if len(token)<15 else f"integer-digits-{len(token)}"
        items.append(Case("number-"+label,good.replace(b'"raw_value":72',b'"raw_value":'+token)))
    for token in (b"NaN",b"Infinity",b"-Infinity",b"1e999"):
        items.append(Case("seed-number-"+token.decode(),good,b'{"terms":['+token+b']}'))
    for depth in (988,994,1000,1005):
        nested=b"["*depth+b"0"+b"]"*depth
        items.append(Case(f"feed-depth-{depth}",nested+b"\n"))
        items.append(Case(f"seed-depth-{depth}",good,nested))
    corroborating = [row(72,"FC","b"),row(72.0,"FC","a",kind="lab"),ta]
    conflicts = [row(72,"FC","b"),row(91,"FC","a"),ta]
    for label,group in (("corroboration",corroborating),("conflict",conflicts)):
        for n,p in enumerate(itertools.permutations(group)):
            items.append(Case(f"{label}-perm-{n}",b"".join(p),group=label))
    assert len(items)==len({c.name for c in items})
    return items

def verify_oracle(root: Path, label: str) -> None:
    expected = ORACLES[label]["blobs"]
    actual = {str(p.relative_to(root)):p for p in (root/"src").rglob("*")
              if p.is_file() and p.suffix != ".pyc" and "__pycache__" not in p.parts}
    assert set(actual)==set(expected), "Oracle path set differs"
    for name,p in actual.items():
        assert git_blob(p.read_bytes())==expected[name], f"Oracle drift: {name}"

@dataclass(frozen=True)
class Observation:
    rc: int
    stdout: bytes
    stderr: bytes
    after: bytes | None
    residual: tuple[str,...]
    def summary(self, root: Path) -> dict[str, object]:
        return {"exit":self.rc,"stdout_sha256":digest(self.stdout),
                "stderr_sha256":digest(self.stderr),
                "stderr_first_line":(self.stderr.decode(errors="backslashreplace")
                                      .replace(str(root),"<synthetic-dir>").splitlines() or [""])[0][:160],
                "target_sha256":None if self.after is None else digest(self.after),
                "residual":list(self.residual)}

def run_case(case: Case, backend: list[str], source: Path | None,
             root: Path, surface: str) -> Observation:
    input_file=root/"input.jsonl"; input_file.write_bytes(case.data)
    seed=root/"seed.json"; target=root/"record.txt"
    seed.unlink(missing_ok=True); target.unlink(missing_ok=True)
    args = [*backend,"compile",str(input_file),*case.extra]
    if isinstance(case.seed,bytes):
        seed.write_bytes(case.seed); args.extend(["--policy-seed",str(seed)])
    elif case.seed=="missing":
        args.extend(["--policy-seed",str(root/"missing.json")])
    elif case.seed=="directory":
        args.extend(["--policy-seed",str(root/"seed-dir")])
    if surface=="existing":
        target.write_bytes(PRIOR)
    if surface!="stdout":
        args.extend(["--output",str(target)])
    before = set(p.name for p in root.iterdir())
    env = {"PATH":os.defpath,"HOME":str(root),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
           "PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1","PYTHONHASHSEED":"0"}
    if source is not None:
        env["PYTHONPATH"]=str(source/"src")
    result=subprocess.run(args,env=env,capture_output=True,timeout=10,check=False,cwd=root)
    after=target.read_bytes() if target.is_file() else None
    extra=tuple(sorted({p.name for p in root.iterdir()}-before-{"record.txt"}))
    return Observation(result.returncode,result.stdout,result.stderr,after,extra)

def verify_publication(case: Case, obs: dict[str,Observation]) -> list[str]:
    errors=[]; out=obs["stdout"]
    for surface in ("existing","absent"):
        item=obs[surface]
        if item.rc!=out.rc or item.stderr!=out.stderr:
            errors.append(f"{case.name}:{surface} exit/diagnostic differ")
        if item.stdout:
            errors.append(f"{case.name}:{surface} emitted stdout")
        expected=(out.stdout if out.rc==0 else PRIOR if surface=="existing" else None)
        if item.after!=expected:
            errors.append(f"{case.name}:{surface} publication effect differs")
    if out.rc!=0 and out.stdout:
        errors.append(f"{case.name}: rejection emitted stdout")
    if out.rc==0 and (not out.stdout or out.stderr):
        errors.append(f"{case.name}: success lacks clean document")
    if any(x.residual for x in obs.values()):
        errors.append(f"{case.name}: residual files")
    # This checks observable filesystem state, not syscall absence.
    return errors

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official",type=Path,required=True)
    parser.add_argument("--experimental",type=Path,required=True)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--reference-only",action="store_true")
    modes.add_argument("--candidate",type=Path)
    parser.add_argument("--compare",choices=("official","experimental"),default="experimental")
    parser.add_argument("--report",type=Path)
    opts=parser.parse_args()
    verify_oracle(opts.official,"official");verify_oracle(opts.experimental,"experimental")
    native=None
    if opts.candidate is not None:
        candidate=opts.candidate.resolve()
        if not candidate.is_file() or not os.access(candidate,os.X_OK) or candidate.open("rb").read(4)!=b"\x7fELF":
            parser.error("candidate must be a local executable ELF (not a Python wrapper)")
        native=[str(candidate)]
    cases=corpus()
    python_cli=[sys.executable,"-c","from clinical_compiler.cli import main; raise SystemExit(main())"]
    report={"mode":"REFERENCE_ONLY" if native is None else "NATIVE_DIFFERENTIAL",
            "python":sys.version,"platform":platform.platform(),"oracle_pins":{k:v["commit"] for k,v in ORACLES.items()},
            "candidate_tested":native is not None,"case_count":len(cases),"cases":[],
            "divergences":[],"failures":[]}
    groups:dict[tuple[str,str],Observation]={}
    with tempfile.TemporaryDirectory(prefix="blood-differential-synthetic-") as path:
        root=Path(path);(root/"seed-dir").mkdir()
        for case in cases:
            observations={}
            for name,backend,src in [("official",python_cli,opts.official.resolve()),
                                      ("experimental",python_cli,opts.experimental.resolve())]+(
                                      [] if native is None else [("native",native,None)]):
                obs={s:run_case(case,backend,src,root,s) for s in ("stdout","existing","absent")}
                observations[name]=obs
                report["failures"].extend(f"{name}:{x}" for x in verify_publication(case,obs))
                if case.group:
                    key=(name,case.group)
                    if key in groups and groups[key]!=obs["stdout"]:
                        report["failures"].append(f"{name}:{case.group} permutation changed outcome")
                    groups.setdefault(key,obs["stdout"])
            if observations["official"]!=observations["experimental"]:
                report["divergences"].append(case.name)
            if native is not None and observations["native"]!=observations[opts.compare]:
                report["failures"].append(f"native:{case.name} differs from {opts.compare}")
            report["cases"].append({"name":case.name,"input_sha256":digest(case.data),
                "seed_sha256":digest(case.seed) if isinstance(case.seed,bytes) else None,
                "seed_status":case.seed if isinstance(case.seed,str) else "absent" if case.seed is None else "explicit-synthetic",
                "owner_decision_required":case.owner_decision,
                "results":{k:{s:x.summary(root) for s,x in v.items()} for k,v in observations.items()}})
    report["native_verdict"]="NOT_VERIFIED" if native is None else "FAIL" if report["failures"] else "PASS_TECHNICAL_CORPUS_ONLY"
    report["reference_verdict"]="PASS_OBSERVABLE_PUBLICATION_AND_PERMUTATIONS" if not report["failures"] else "FAIL"
    if opts.report:
        opts.report.write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n")
    print("mode",report["mode"],"case_count",len(cases),"python",sys.version.split()[0])
    print("oracle divergences:",len(report["divergences"]),",".join(report["divergences"]))
    print("failures:",len(report["failures"]),report["failures"][:12])
    print("NATIVE",report["native_verdict"])
    return 1 if report["failures"] else 0

if __name__=="__main__":
    raise SystemExit(main())
