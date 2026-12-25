#!/usr/bin/env python3
"""Experimental portable R1 acceptance; historical oracles remain untouched.

Literal goldens define only the owner-adjudicated differences and additional
synthetic boundary fixtures. Historical comparisons are retained for all
94 cases; never infer the portable expected output from a reference process.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile

import differential_current as historical

HERE=Path(__file__).resolve().parent
GOLDENS=HERE/"portable-goldens.json"
SURFACES=("stdout","existing","absent")
ADJUDICATED={
    "unicode-version-key","invalid-mode","no-seed-historical-deferral",
    "feed-depth-988","seed-depth-988","feed-depth-994","seed-depth-994",
    "feed-depth-1000","seed-depth-1000","feed-depth-1005","seed-depth-1005",
}
# The 17 prior hardened-vs-original differences, independent of this proposal.
HARDENING={
    "alternate-provenance-start","alternate-provenance-mid","alternate-terminal-absence",
    "duplicate-value","duplicate-escaped-value","duplicate-nested-origin",
    "duplicate-key-with-good-sibling","seed-duplicate-key","seed-escaped-duplicate-key",
    "number-NaN","number-Infinity","number--Infinity","number-1e999","number--1e999",
    "seed-number-NaN","seed-number-Infinity","seed-number--Infinity",
}

def validate_expected(entry: dict) -> None:
    assert set(entry)=={"exit","stdout","stderr"}
    assert type(entry["exit"]) is int and entry["exit"] in (0,2,3,4,5,6,7,8,9,10,70)
    assert isinstance(entry["stdout"],str) and isinstance(entry["stderr"],str)
    assert bool(entry["stdout"])==(entry["exit"]==0)
    assert bool(entry["stderr"])==(entry["exit"]!=0)
    for field in ("stdout","stderr"):
        value=entry[field];value.encode("utf-8")
        assert not value or value.endswith("\n")

def load_goldens() -> tuple[dict[str,dict],list[historical.Case],dict[str,dict]]:
    data=json.loads(GOLDENS.read_text())
    assert data["format"]==1 and data["status"]=="EXPERIMENTAL_PROPOSED"
    adj=data["historical_adjudicated"]
    assert set(adj)==ADJUDICATED and len(adj)==11
    for key,item in adj.items():
        assert set(item)=={"category","expected"}
        validate_expected(item["expected"])
    extensions=[];expected={}
    for item in data["portable_extensions"]:
        assert set(item)=={"name","data","seed_kind","seed","expected"}
        name=item["name"];assert name.startswith("portable-") and name not in expected
        seed_kind=item["seed_kind"];seed_value=item["seed"]
        if seed_kind=="literal":
            assert isinstance(seed_value,str);seed=seed_value.encode("utf-8")
        elif seed_kind in ("missing","directory"):
            assert seed_value is None;seed=seed_kind
        elif seed_kind=="absent":
            assert seed_value is None;seed=None
        else:
            raise AssertionError(f"unrecognized synthetic seed kind {seed_kind}")
        validate_expected(item["expected"])
        extensions.append(historical.Case(name,item["data"].encode("utf-8"),seed))
        expected[name]=item["expected"]
    assert len(extensions)==21
    cases=historical.corpus()
    assert len(cases)==94 and ADJUDICATED.issubset({c.name for c in cases})
    assert len({c.name for c in cases}-ADJUDICATED)==83
    assert not ({c.name for c in cases}&expected.keys())
    return adj,extensions,expected

def literal_observation(golden:dict,root:Path,surface:str) -> historical.Observation:
    rc=golden["exit"];document=golden["stdout"].encode("utf-8")
    # Only expand paths created by this harness. Do not rewrite actual stderr.
    err=golden["stderr"].replace("{seed_path}",str(root/"seed.json")).replace("{missing_path}",str(root/"missing.json")).encode("utf-8")
    out=document if surface=="stdout" else b""
    after=None if surface=="stdout" else document if rc==0 else historical.PRIOR if surface=="existing" else None
    return historical.Observation(rc,out,err,after,())

def summary(observations:dict[str,historical.Observation],root:Path)->dict:
    return {s:x.summary(root) for s,x in observations.items()}

def main()->int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixtures-only",action="store_true")
    p.add_argument("--official",type=Path);p.add_argument("--experimental",type=Path)
    p.add_argument("--candidate",type=Path);p.add_argument("--report",type=Path)
    opts=p.parse_args()
    adj,extensions,extra=load_goldens()
    if opts.fixtures_only:
        # Verify the fixed literal expectations and output-effect mapping,
        # not a native process result or agreement with an implementation.
        root=Path("/synthetic-fixture-root")
        for g in [*(x["expected"] for x in adj.values()),*extra.values()]:
            obs={s:literal_observation(g,root,s) for s in SURFACES}
            assert not historical.verify_publication(historical.Case("literal-fixture",b""),obs)
        print("LITERAL_FIXTURES_VALID 11 adjudicated + 21 extensions; NATIVE_NOT_VERIFIED")
        return 0
    if not all((opts.official,opts.experimental,opts.candidate,opts.report)):
        p.error("both pinned references, candidate ELF, and report are required")
    historical.verify_oracle(opts.official,"official")
    historical.verify_oracle(opts.experimental,"experimental")
    binary=opts.candidate.resolve()
    if not binary.is_file() or not os.access(binary,os.X_OK) or binary.open("rb").read(4)!=b"\x7fELF":
        p.error("candidate must be executable ELF")
    backends=[("official",[sys.executable,"-c","from clinical_compiler.cli import main; raise SystemExit(main())"],opts.official.resolve()),
              ("experimental",[sys.executable,"-c","from clinical_compiler.cli import main; raise SystemExit(main())"],opts.experimental.resolve()),
              ("native",[str(binary)],None)]
    report={
        "contract":"portable-r1-proposed","scope":"EXPERIMENTAL_ONLY",
        "python":sys.version,"platform":platform.platform(),
        "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),
        "goldens_sha256":hashlib.sha256(GOLDENS.read_bytes()).hexdigest(),
        "oracle_pins":{k:v["commit"] for k,v in historical.ORACLES.items()},
        "historical_count":94,"historical_common_prior":85,"unchanged_required":83,
        "adjudicated_required":11,"extension_required":len(extensions),
        "unchanged_passed":0,"adjudicated_passed":0,"extension_passed":0,
        "hardening_differences":[],"historical_native_differences":[],
        "reference_failures":[],"portable_failures":[],"cases":[]
    }
    groups={}
    original=historical.corpus()
    with tempfile.TemporaryDirectory(prefix="blood-portable-synthetic-") as temp:
        root=Path(temp);(root/"seed-dir").mkdir()
        for case in [*original,*extensions]:
            obs={}
            for label,command,source in backends:
                values={s:historical.run_case(case,command,source,root,s) for s in SURFACES}
                obs[label]=values
                target=report["portable_failures"] if label=="native" else report["reference_failures"]
                target.extend(f"{label}:{f}" for f in historical.verify_publication(case,values))
                if case.group:
                    key=(label,case.group)
                    if key in groups and groups[key]!=values["stdout"]:
                        target.append(f"{label}:{case.group} permutation changed outcome")
                    groups.setdefault(key,values["stdout"])
            is_historical=case.name not in extra
            if is_historical and obs["official"]!=obs["experimental"]:
                report["hardening_differences"].append(case.name)
            if is_historical and obs["native"]!=obs["experimental"]:
                report["historical_native_differences"].append(case.name)
            if case.name in adj:
                category=adj[case.name]["category"]
                golden=adj[case.name]["expected"]
                expected={s:literal_observation(golden,root,s) for s in SURFACES}
                bucket="adjudicated_passed"
            elif case.name in extra:
                category="portable-boundary-extension"
                golden=extra[case.name]
                expected={s:literal_observation(golden,root,s) for s in SURFACES}
                bucket="extension_passed"
            else:
                category="unchanged-hardened-reference"
                golden=None
                expected=obs["experimental"]
                bucket="unchanged_passed"
            exact=obs["native"]==expected
            if exact: report[bucket]+=1
            else: report["portable_failures"].append(f"{case.name}: differs from {category}")
            report["cases"].append({"name":case.name,"category":category,"portable_exact":exact,
                                   "historical_exact":obs["native"]==obs["experimental"],
                                   "literal":golden,"expected":summary(expected,root),
                                   "observations":{k:summary(v,root) for k,v in obs.items()}})
    if set(report["hardening_differences"])!=HARDENING:
        report["reference_failures"].append("pinned original/hardened comparison changed")
    unexpected=set(report["historical_native_differences"])-ADJUDICATED
    if unexpected:
        report["portable_failures"].append("unadjudicated historical differences: "+", ".join(sorted(unexpected)))
    good=(not report["reference_failures"] and not report["portable_failures"] and
          report["unchanged_passed"]==83 and report["adjudicated_passed"]==11 and
          report["extension_passed"]==len(extensions))
    report["native_portable_verdict"]="PASS_SCOPED_EXPERIMENTAL" if good else "FAIL"
    opts.report.write_text(json.dumps(report,indent=2,ensure_ascii=True)+"\n")
    print("PORTABLE",report["native_portable_verdict"],"unchanged",report["unchanged_passed"],"/83",
          "adjudicated",report["adjudicated_passed"],"/11","extension",report["extension_passed"],"/",len(extensions))
    print("Historical differences (retained):",report["historical_native_differences"])
    print("Original/hardened comparison:",len(report["hardening_differences"]),"differences")
    print("Portable failures:",report["portable_failures"][:30])
    print("Reference failures:",report["reference_failures"][:20])
    return 0 if good else 1

if __name__=="__main__":
    raise SystemExit(main())
