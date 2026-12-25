#!/usr/bin/env python3
"""Literal native help acceptance, independent from the 115-case corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

# Authored from the explicit-seed requirement, not read from Blood or Python.
EXPECTED = """usage: clinical-compiler compile [-h] [--mode {NURSING_RECORD_TELEGRAPHIC}]
                                 --policy-seed PATH [--output PATH]
                                 INPUT

positional arguments:
  INPUT                 Path to the input artifact satisfying the frozen
                        contract.

options:
  -h, --help            show this help message and exit
  --mode {NURSING_RECORD_TELEGRAPHIC}
                        Document mode (default and only R1 mode).
  --policy-seed PATH    Required seed JSON {'terms': [...]} from the policy
                        decision owner, with at least one non-empty string.
                        Structural validation only; no clinical approval.
  --output PATH         Document destination (default stdout; written
                        atomically).
""".encode("utf-8")

def main()->int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate",required=True,type=Path)
    args=p.parse_args();binary=args.candidate.resolve()
    assert binary.is_file() and os.access(binary,os.X_OK)
    with binary.open("rb") as f: assert f.read(4)==b"\x7fELF","native candidate only"
    reports=[]
    for case in ("long-help","short-help","existing-output","absent-output"):
        with tempfile.TemporaryDirectory(prefix="blood-r1-help-synthetic-") as d:
            root=Path(d);target=root/"record.txt";prior=b"prior synthetic document\n"
            if case=="existing-output": target.write_bytes(prior)
            original=set(root.iterdir())
            cmd=[str(binary),"compile","-h" if case=="short-help" else "--help"]
            if case.endswith("-output"):cmd.extend(["--output",str(target)])
            result=subprocess.run(cmd,cwd=root,env={"PATH":os.defpath,"HOME":d,"LANG":"C.UTF-8","LC_ALL":"C.UTF-8"},capture_output=True,timeout=10,check=False)
            assert result.returncode==0,(case,result.returncode)
            assert result.stderr==b"",(case,"unexpected stderr")
            assert result.stdout==EXPECTED,(case,"help stdout differs from literal contract")
            assert set(root.iterdir())==original,(case,"filesystem changed")
            if case=="existing-output":assert target.read_bytes()==prior
            else:assert not target.exists()
            reports.append({"case":case,"exit":result.returncode,"help_sha256":hashlib.sha256(result.stdout).hexdigest()})
    print(json.dumps({"help_gate":"PASS_SCOPED_EXPERIMENTAL","case_count":len(reports),"cases":reports},indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
