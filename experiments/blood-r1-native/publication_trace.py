#!/usr/bin/env python3
"""Native R1 end-to-end publication fault gate (Linux, synthetic only).

Requires the exact newly built ELF and strace; no interpreter wrappers,
install, remote service, or production data. Does not normalize dynamic
OSError paths or claim byte-parity for those faults; that remains a
separate exact-diagnostic requirement.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROW = b'{"fact_id":"synthetic-id","field_id":"FC","raw_value":72,"provenance":{"source_kind":"monitor","source_ref":"synthetic-origin"}}\n'
DUP = ROW.replace(b'"raw_value":72',b'"raw_value":72,"raw_value":73')
SEED = b'{"terms":["synthetic-neutral-veto"]}'
DOCUMENT = b"FC: 72 [present] [monitor synthetic-origin]\nTA: unknown [not_assessed]\n"
PRIOR = b"old synthetic document\n"
# The planned trace must observe syscall classes; no inferred clean run.
MUTATION = re.compile(r"\b(?:creat|mkdir(?:at)?|rmdir|unlink(?:at)?|rename(?:at2?)?|link(?:at)?|symlink(?:at)?|truncate|ftruncate|chmod|fchmod(?:at)?|chown|fchown(?:at)?)\(")
WRITE_OPEN = re.compile(r"\bopen(?:at2?)?\(.*O_(?:WRONLY|RDWR|CREAT|TRUNC|TMPFILE)")
RENAME = re.compile(r"\brename(?:at2?)?\(")
SYNC = re.compile(r"\b(?:fsync|fdatasync)\(")
EXEC = re.compile(r"\bexecve(?:at)?\(")
SPAWN = re.compile(r"\b(?:fork|vfork|clone(?:3)?)\(")

def assess_trace(trace: str) -> dict[str, object]:
    rows = trace.splitlines()
    successful = [i for i,row in enumerate(rows) if " = 0" in row and "INJECTED" not in row]
    return {
        "exec_attempts":sum(bool(EXEC.search(row)) for row in rows),
        "spawn_attempts":sum(bool(SPAWN.search(row)) for row in rows),
        "mutation_attempts":sum(bool(MUTATION.search(row) or WRITE_OPEN.search(row)) for row in rows),
        "renames":[i for i in successful if RENAME.search(rows[i])],
        "syncs":[i for i in successful if SYNC.search(rows[i])],
        "injected":sum("INJECTED" in row for row in rows),
    }

def exercise(binary: Path, *, label: str, initial: str, data: bytes=ROW,
             seed: bytes|None=SEED, injection: str|None=None, expected_exit: int=0,
             published: bool=True) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="r1-native-synthetic-") as temp:
        root=Path(temp); source=root/"input.jsonl"; policy=root/"seed.json"
        parent=root/"out"; parent.mkdir(); target=parent/"record.txt"
        source.write_bytes(data)
        if seed is not None: policy.write_bytes(seed)
        if initial=="existing":
            target.write_bytes(PRIOR); target.chmod(0o644); os.link(target,root/"old-link")
        before=set(root.rglob("*")); stat_before=target.stat() if target.exists() else None
        with tempfile.TemporaryDirectory(prefix="r1-trace-") as traces:
            trace=Path(traces)/"trace"
            cmd=["strace","-f","-s","512","-o",str(trace),
                 "-e","trace=%file,%process,write,fsync,fdatasync"]
            if injection: cmd.extend(["-e",f"inject={injection}"])
            cmd.extend([str(binary),"compile",str(source)])
            if seed is not None: cmd.extend(["--policy-seed",str(policy)])
            cmd.extend(["--output",str(target)])
            env={"PATH":os.defpath,"HOME":temp,"LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
            result=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=15,check=False)
            if not trace.is_file(): raise AssertionError("strace did not observe executable")
            report=assess_trace(trace.read_text(errors="replace"))
        assert result.returncode==expected_exit,(label,result.returncode,result.stderr[:200])
        assert not result.stdout,(label,"unexpected stdout")
        assert bool(result.stderr)==bool(expected_exit),(label,"error envelope")
        # Linux-specific ELF execution only; no fork/exec wrapper or helper.
        assert report["exec_attempts"]==1 and report["spawn_attempts"]==0,(label,report)
        if injection: assert report["injected"]==1,(label,report)
        else: assert report["injected"]==0,(label,report)
        assert set(root.rglob("*"))==before|({target} if published else set()),(label,"residual files")
        if published:
            assert target.is_file() and not target.is_symlink()
            assert target.read_bytes()==DOCUMENT and target.stat().st_mode&0o777==0o600
            assert len(report["renames"])==1,(label,report)
            ren=report["renames"][0]
            assert any(s<ren for s in report["syncs"]),(label,"no successful pre-rename sync")
            if not injection: assert any(s>ren for s in report["syncs"]),(label,"no directory sync")
        elif initial=="existing":
            assert target.read_bytes()==PRIOR and target.stat().st_ino==stat_before.st_ino
            assert target.stat().st_mode&0o777==0o644
        else: assert not target.exists()
        if initial=="existing": assert (root/"old-link").read_bytes()==PRIOR
        if not published: assert not report["renames"],(label,report)
        if expected_exit in (2,3,4,5,6,7,8,9,10):
            assert not report["mutation_attempts"],(label,"pre-emission rejection attempted filesystem mutation",report)
        return {"case":label,"initial":initial,"exit":result.returncode,"published":published,**report}

def main()->int:
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--candidate",type=Path)
    p.add_argument("--trace-parser-self-test",action="store_true"); opts=p.parse_args()
    if opts.trace_parser_self_test:
        # Unit fixture, NOT an actual process trace or native execution.
        sample='12 execve("native", ["native"], 0x0) = 0\n12 openat(AT_FDCWD, "file", O_WRONLY|O_CREAT, 0600) = 3\n12 fsync(3) = 0\n12 renameat(3, "tmp", 3, "file") = 0\n12 fsync(3) = 0\n'
        assert assess_trace(sample)=={"exec_attempts":1,"spawn_attempts":0,"mutation_attempts":2,"renames":[3],"syncs":[2,4],"injected":0}
        assert assess_trace('12 fsync(3) = -1 EIO (INJECTED)')["injected"]==1
        assert assess_trace('12 clone3({}, 8) = 99\n99 execve("helper", [], 0) = 0')["spawn_attempts"]==1
        print("TRACE_PARSER_FIXTURE_PASS; NATIVE_NOT_VERIFIED"); return 0
    if not opts.candidate or not shutil.which("strace"):
        p.error("native ELF and strace required")
    binary=opts.candidate.resolve()
    with binary.open("rb") as f: assert f.read(4)==b"\x7fELF","not a native ELF"
    cases=[]
    for initial in ("existing","absent"):
        cases.append(exercise(binary,label="clean",initial=initial))
        cases.append(exercise(binary,label="invalid-record",initial=initial,data=DUP,expected_exit=3,published=False))
        cases.append(exercise(binary,label="invalid-policy",initial=initial,seed=b'{"terms":[]}',expected_exit=2,published=False))
        overdepth=b"["*17+b"0"+b"]"*17
        cases.append(exercise(binary,label="portable-feed-depth-17",initial=initial,data=overdepth+b"\n",expected_exit=3,published=False))
        cases.append(exercise(binary,label="portable-seed-depth-17",initial=initial,seed=overdepth,expected_exit=2,published=False))
        cases.append(exercise(binary,label="portable-explicit-seed-absent",initial=initial,seed=None,expected_exit=2,published=False))
        for fault in ("write:error=ENOSPC:when=1","fsync:error=EIO:when=1","renameat:error=EIO:when=1"):
            cases.append(exercise(binary,label=fault,initial=initial,injection=fault,expected_exit=70,published=False))
        cases.append(exercise(binary,label="directory-sync-failure",initial=initial,injection="fsync:error=EIO:when=2",expected_exit=70,published=True))
    print(json.dumps({"native_publication_gate":"PASS_SCOPED","cases":cases},indent=2)); return 0

if __name__=="__main__": sys.exit(main())
