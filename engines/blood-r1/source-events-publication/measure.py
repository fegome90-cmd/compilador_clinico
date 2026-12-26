"""Scope only: real R1 publication with exact synthetic oracle + ordered source events."""
from __future__ import annotations
import argparse, contextlib, importlib.util, io, json, os, re, stat, subprocess, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from prepare import LABELS, OUTCOME_IDS, EXPECTED, TITLE, ORACLE, require, sha, blob, pinned

REUSE = {"validate.py":"6ca800f24579a75d574ae1a1f7e41af41b88c9ad","probe.py":"343f909ae6ec495257ea73c0685b70279a814e81","verify_fixture.py":"782e30bf79fccb0f3bb958f96fd4015e3ac37628"}
COMPILER_SHA = "94a976eface5c6d2aa6e47ecc67791e0efbd041c6cc01b56c430428855e3d654"
GATE = "BLOCKED_UNVERIFIED_SOURCE_MAPPING"
CANDIDATE = "d85f272ac8199e68d6204557e0b4cbd59f2e86f3"
FROZEN_PUBLISH = "53bc5dcd650010c9c86c527d3281f896538ccd4a"
TRACE_SELECTION = "trace=%file,%process,write,fsync,fdatasync"
PREPARE_SHA = "387ee5c25f41708366b7d5ce2c646c7de61e3a8e817bce0aadfb139e1912e8be"
# Syscall identity must be a full observed row, never a substring from a quoted argument.
ROW = re.compile(r"^\s*(?:(?:\[pid\s+)?(?P<pid>[1-9][0-9]*)(?:\])?\s+)?(?P<op>[a-z][a-z0-9_]*)\((?P<args>.*)\)\s+=\s+(?P<rc>-?\d+)(?P<tail>.*)$")
EVENT_FLAGS = frozenset(("O_WRONLY","O_CREAT","O_EXCL","O_NOFOLLOW","O_CLOEXEC"))
PATH_ARGS = {
    "open": (0,), "openat": (1,), "openat2": (1,), "creat": (0,),
    "mkdir": (0,), "mkdirat": (1,), "rmdir": (0,), "unlink": (0,), "unlinkat": (1,),
    "rename": (0,1), "renameat": (1,3), "renameat2": (1,3),
    "link": (0,1), "linkat": (1,3), "symlink": (0,1), "symlinkat": (0,2),
    "truncate": (0,), "chmod": (0,), "fchmodat": (1,), "chown": (0,), "fchownat": (1,),
}
AT_PATH_FD = {"openat": {1:0}, "openat2":{1:0}, "mkdirat":{1:0}, "unlinkat":{1:0},
              "renameat":{1:0,3:2}, "renameat2":{1:0,3:2}, "linkat":{1:0,3:2},
              "symlinkat":{2:1}, "fchmodat":{1:0}, "fchownat":{1:0}}
def fields(text):
    # Split actual syscall arguments outside quoted text and openat2's bounded struct.
    parts=[];start=0;quoted=False;escaped=False;depth=0
    for i,c in enumerate(text):
        if quoted:
            if escaped: escaped=False
            elif c=="\\": escaped=True
            elif c=='"': quoted=False
        elif c=='"': quoted=True
        elif c=="{": depth+=1
        elif c=="}": depth-=1;require(depth>=0,"unbalanced syscall struct")
        elif c=="," and depth==0:
            parts.append(text[start:i].strip());start=i+1
    require(not quoted and not escaped and depth==0,"unfinished syscall arguments")
    parts.append(text[start:].strip())
    require(all(parts),"empty mutation argument")
    return parts
def mutation_signature(raw, root, target, event_path, oracle):
    """Compare *all* mutations counted by the existing oracle, not only their count.

    Normalization is intentionally narrow: exact synthetic root, exact AtomicFile
    sibling temp basename with observed process pid and u64 nonce. Unique temp
    identities get ordered aliases so cleanup/rename refer to the same file.
    No stripping path fragments or ignoring unknown/unbound descriptor mutations.
    Open-like positive fd returns are typed successes, not raw descriptor numbers:
    the sole private sink can shift subsequent descriptor allocation.
    """
    require(root.is_absolute() and target.is_absolute() and target.parent.parent==root,"unexpected synthetic root/target")
    require(event_path is None or (event_path.is_absolute() and root not in event_path.parents),"event path not isolated")
    aliases={}; signature=[]; event_open=None
    root_text=str(root); relative_parent=target.parent.relative_to(root).as_posix()
    temp_rx=re.compile(r"\."+re.escape(target.name)+r"\.blood-tmp-([1-9][0-9]*)-(0|[1-9][0-9]*)")
    def unquote(token):
        # Frozen synthetic root/name fixtures are ASCII and use no escapable chars.
        m=re.fullmatch(r'"([A-Za-z0-9_./+@-]+)"',token)
        require(m is not None,"unbound, escaped or truncated mutation path")
        return m.group(1)
    def path_token(path,pid):
        if path==root_text: return "$ROOT"
        if path.startswith(root_text+"/"): prefix="$ROOT/";rel=path[len(root_text)+1:]
        elif not path.startswith("/"): prefix="$CWD/";rel=path
        else: return path  # Exact non-root path; never hide changes outside our scratch.
        if rel.startswith(relative_parent+"/"):
            tail=rel[len(relative_parent)+1:];m=temp_rx.fullmatch(tail)
            if m:
                require(pid is not None and int(m.group(1))==int(pid) and int(pid)<2**31 and int(m.group(2))<2**64,"unbound AtomicFile temp identity")
                key=(relative_parent,tail)
                if key not in aliases:aliases[key]=len(aliases)
                rel=relative_parent+"/."+target.name+".blood-tmp-$ID"+str(aliases[key])
        return prefix+rel
    for row in raw.splitlines():
        if not (oracle.MUTATION.search(row) or oracle.WRITE_OPEN.search(row)):continue
        m=ROW.fullmatch(row)
        require(m is not None,"unparsed mutation row")
        op=m.group("op");args=fields(m.group("args"));rc=int(m.group("rc"));tail=m.group("tail").strip()
        # errno/injection are real observed outcomes, normalized prose is irrelevant.
        err=re.match(r"([A-Z][A-Z0-9]+)(?:\s|$)",tail)
        errno=err.group(1) if err else None;injected=tail.endswith("(INJECTED)")
        require((rc<0 and errno is not None) or (rc>=0 and errno is None),"ambiguous mutation return")
        require(op in PATH_ARGS,"unsupported/descriptor-only mutation: "+op)
        path_indexes=PATH_ARGS[op]
        require(max(path_indexes)<len(args),"mutation path argument missing")
        actual={i:unquote(args[i]) for i in path_indexes}
        for i,fd_index in AT_PATH_FD.get(op,{}).items():
            require(fd_index<len(args) and (args[fd_index]=="AT_FDCWD" or actual[i].startswith("/")),"unknown relative dirfd mutation")
        opens=op in {"open","openat","openat2","creat"}
        # Exclude ONLY the real successful open of the exact fresh event path, not
        # a path-shaped substring, failed attempt, unlink, second open, or count.
        if event_path is not None and str(event_path) in actual.values():
            require(event_open is None and op in {"open","openat"} and args[path_indexes[0]]=='"'+str(event_path)+'"'
                and (op!="openat" or args[0]=="AT_FDCWD") and len(args)==(3 if op=="open" else 4)
                and frozenset(args[-2].split("|"))==EVENT_FLAGS and len(args[-2].split("|"))==len(EVENT_FLAGS)
                and args[-1]=="0600" and rc>=0 and errno is None and not injected,"unproven or additional event-path mutation")
            event_open={"op":op,"path":"$EVENT_EXACT","flags":sorted(EVENT_FLAGS),"mode":"0600","rc":"FD_OPENED","errno":None,"injected":False}
            continue
        for i,value in actual.items():args[i]=path_token(value,m.group("pid"))
        signature.append({"op":op,"args":args,"rc":"FD_OPENED" if opens and rc>=0 else rc,"errno":errno,"injected":injected})
    expected=oracle.assess_trace(raw)["mutation_attempts"]
    require(len(signature)+int(event_open is not None)==expected,"mutation signature does not account for every oracle mutation")
    return signature,event_open
def load(path, name, pin):
    pinned(path,pin)
    spec=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m;spec.loader.exec_module(m);return m
def trace_signature(raw):
    # Independent compare of intercepted syscall classes, order, return values and injection.
    # Never compare volatile descriptor numbers or process/temporary paths.
    out=[]
    for row in raw.splitlines():
        m=re.search(r"\b(write|fsync|fdatasync|rename|renameat|renameat2)\(.*\)\s+=\s+(-?\d+)(?:\s+([A-Z][A-Z0-9]+))?",row)
        if m: out.append([m.group(1),int(m.group(2)),m.group(3),"INJECTED" in row])
        elif re.search(r"\b(?:write|fsync|fdatasync|rename|renameat|renameat2)\(",row):
            raise ValueError("unparsed intercepted call")
    return out
def state(path):
    if not path.exists():
        require(not path.is_symlink(),"unexpected symlink")
        return {"exists":False}
    require(path.is_file() and not path.is_symlink(),"unexpected file type")
    return {"exists":True,"sha256":sha(path.read_bytes()),"mode":stat.S_IMODE(path.stat().st_mode)}
def observed_process(cmd, kwargs, *, binary, trace_events, runner, oracle):
    # The exact original oracle constructs the strace command and filesystem.
    # Only copy its env and add the private event path for the instrumented arm.
    require(cmd[0]=="strace" and cmd.count(str(binary))==1 and TRACE_SELECTION in cmd
            and cmd[cmd.index(str(binary))+1]=="compile","oracle invocation drift")
    expect=kwargs["env"]
    require(set(expect)=={"PATH","HOME","LANG","LC_ALL"},"oracle env drift")
    env=dict(expect)
    if trace_events is not None:
        require(trace_events.is_absolute() and not trace_events.exists() and not trace_events.is_symlink(),"stale event path")
        env["BLOOD_SOURCE_PROBE_TRACE"]=str(trace_events)
    target=Path(cmd[cmd.index("--output")+1])
    require(target.is_absolute() and target.parent.parent==Path(kwargs["cwd"]),"unexpected target")
    prior=target.stat() if target.exists() else None
    kwargs=dict(kwargs);kwargs["env"]=env
    result=subprocess.run(cmd,**kwargs)
    syscalls=runner.read_regular(Path(cmd[cmd.index("-o")+1]),2*1024*1024).decode("utf-8")
    mutations,event_open=mutation_signature(syscalls,Path(kwargs["cwd"]),target,trace_events,oracle)
    return result, {"exit":result.returncode,"stdout":result.stdout.hex(),"stderr":result.stderr.hex(),
      "target":state(target),"old_link":state(Path(kwargs["cwd"])/"old-link"),
      "same_inode":bool(prior is not None and target.exists() and target.stat().st_ino==prior.st_ino),
      "injected_syscalls":trace_signature(syscalls),"mutations":mutations},event_open
@contextlib.contextmanager
def paired_fixture_root(pairs,rank):
    # One exact absolute synthetic work path per case, recreated sequentially.
    # No arbitrary recursive deletion: the only reusable fixture entries are the
    # oracle's known disposable source, seed, hardlink and target/output dir.
    require(pairs.is_absolute() and pairs.resolve(strict=True)==pairs and pairs.is_dir()
            and not pairs.is_symlink() and stat.S_IMODE(pairs.stat().st_mode)==0o700
            and pairs.stat().st_uid==os.getuid()
            and type(rank) is int and 0<=rank<=20,"invalid owned paired scratch")
    parent_stat=pairs.stat()
    root=pairs/f"case-{rank:02d}"
    require(root.parent==pairs and not root.exists() and not root.is_symlink(),"fixture root not fresh")
    root.mkdir(mode=0o700)
    made=root.stat()
    try:
        yield str(root)
    except BaseException:
        # Deliberately do not reuse a failed fixture; the enclosing fresh
        # TemporaryDirectory owns it and the gate stops.
        raise
    else:
        require(pairs.is_dir() and not pairs.is_symlink() and root.is_dir() and not root.is_symlink()
                and (pairs.stat().st_dev,pairs.stat().st_ino)==(parent_stat.st_dev,parent_stat.st_ino)
                and (root.stat().st_dev,root.stat().st_ino)==(made.st_dev,made.st_ino)
                and stat.S_IMODE(pairs.stat().st_mode)==stat.S_IMODE(root.stat().st_mode)==0o700
                and pairs.stat().st_uid==root.stat().st_uid==os.getuid(),"paired scratch identity changed")
        allowed_files={"input.jsonl","seed.json","old-link","out/record.txt"}
        allowed_dirs={"out"}
        # Inspect entire known fixture before unlinking anything. Unknown entries
        # and symlinks fail closed; never sweep uncontrolled paths.
        files=[];dirs=[]
        for child in root.rglob("*"):
            relative=child.relative_to(root).as_posix()
            info=child.lstat()
            if relative in allowed_files and stat.S_ISREG(info.st_mode):files.append(child)
            elif relative in allowed_dirs and stat.S_ISDIR(info.st_mode):dirs.append(child)
            else:raise ValueError("unexpected paired fixture entry")
        for child in files:child.unlink()
        for child in dirs:child.rmdir()
        root.rmdir()
        require(not root.exists() and not root.is_symlink(),"paired fixture root cleanup incomplete")
def run_existing(oracle,runner,binary,events_dir,pairs):
    captures=[]; original=oracle.exercise; original_subprocess=oracle.subprocess
    original_tempfile=oracle.tempfile
    original_argv=sys.argv; output=io.StringIO()
    def recording_exercise(candidate,**case):
        require(candidate==binary and case["label"] in EXPECTED,"unknown oracle case")
        label=case["label"]; expected=EXPECTED[label]
        rank=len(captures);require(rank<20,"existing oracle rank drift")
        trace=None if events_dir is None else events_dir/f"event-{rank}"
        called=[];allocated=[]
        def synthetic_tempdir(*args,**kwargs):
            # The pinned oracle has exactly these two temporary-directory roles.
            # Leave strace logs genuinely independent. Substitute ONLY the case work root.
            require(not args and set(kwargs)=={"prefix"},"oracle temporary directory call drift")
            if kwargs["prefix"]=="r1-native-synthetic-":
                require(not allocated,"duplicate oracle fixture directory")
                allocated.append(True);return paired_fixture_root(pairs,rank)
            require(kwargs["prefix"]=="r1-trace-","unknown oracle temporary directory role")
            return tempfile.TemporaryDirectory(**kwargs)
        def patched_run(cmd,**kwargs):
            require(not called and allocated and Path(kwargs["cwd"])==pairs/f"case-{rank:02d}","oracle did not use paired root")
            r,record,event_open=observed_process(cmd,kwargs,binary=binary,trace_events=trace,runner=runner,oracle=oracle)
            called.append((record,event_open));return r
        oracle.subprocess=SimpleNamespace(run=patched_run)
        oracle.tempfile=SimpleNamespace(TemporaryDirectory=synthetic_tempdir)
        try: result=original(candidate,**case)
        finally:
            oracle.subprocess=original_subprocess
            oracle.tempfile=original_tempfile
        require(len(called)==len(allocated)==1 and not (pairs/f"case-{rank:02d}").exists(),"oracle process or paired cleanup not observed")
        ids=None
        if events_dir is not None:
            if expected:
                raw=runner.read_regular(trace,8+64*4)
                require(stat.S_IMODE(trace.stat().st_mode)==0o600,"event mode drift")
                ids=runner.exact_trace(raw,expected,set(range(len(LABELS))))
            else:
                require(not trace.exists() and not trace.is_symlink(),"pre-emission sink mutated filesystem")
                ids=[]
        captures.append({"case":label,"initial":case["initial"],"behavior":called[0][0],"event_open":called[0][1],"oracle":result,"ids":ids,
          "event_sha256":sha(trace.read_bytes()) if trace is not None and trace.exists() else None})
        return result
    try:
        oracle.exercise=recording_exercise;sys.argv=["publication_trace.py","--candidate",str(binary)]
        with contextlib.redirect_stdout(output):
            require(oracle.main()==0,"oracle failed")
    finally:
        oracle.exercise=original;oracle.subprocess=original_subprocess;oracle.tempfile=original_tempfile;sys.argv=original_argv
    report=json.loads(output.getvalue())
    require(report["native_publication_gate"]=="PASS_SCOPED" and len(captures)==len(report["cases"])==20,"oracle case count")
    require([c["oracle"] for c in captures]==report["cases"],"oracle receipts differ")
    for initial in ("existing","absent"):
        require({c["case"] for c in captures if c["initial"]==initial}==set(EXPECTED)-{"create-missing-parent"},"oracle matrix drift")
    return captures
def create_missing_parent(oracle,runner,binary,events_dir,pairs):
    # Deterministic real create failure; no fragile nth-open injection.
    with paired_fixture_root(pairs,20) as t:
        root=Path(t);source=root/"input.jsonl";policy=root/"seed.json"
        source.write_bytes(oracle.ROW);policy.write_bytes(oracle.SEED)
        # The parent intentionally has no entry. The original oracle assumes an existing output dir;
        # its exact 20 cases above remain unmodified.
        target=root/"missing"/"record.txt";before=set(root.rglob("*"));trace_event=None if events_dir is None else events_dir/"event-create"
        with tempfile.TemporaryDirectory(prefix="r1-create-trace-") as logs:
            trace=Path(logs)/"trace"
            cmd=["strace","-f","-s","512","-o",str(trace),"-e",TRACE_SELECTION,str(binary),"compile",str(source),"--policy-seed",str(policy),"--output",str(target)]
            env={"PATH":os.defpath,"HOME":t,"LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
            result,behavior,event_open=observed_process(cmd,{"cwd":root,"env":env,"capture_output":True,"timeout":15,"check":False},binary=binary,trace_events=trace_event,runner=runner,oracle=oracle)
            report=oracle.assess_trace(runner.read_regular(trace,2*1024*1024).decode("utf-8"))
        require(result.returncode==70 and not result.stdout and result.stderr==b"clinical-compiler: internal error: FileNotFoundError: output staging failed\n","create-failure diagnostic")
        require(before==set(root.rglob("*")) and not target.exists() and not target.parent.exists(),"create failure changed destination")
        require(report["exec_attempts"]==1 and report["spawn_attempts"]==report["injected"]==0 and not report["renames"] and not report["syncs"],"create failure side effects")
        ids=None if trace_event is None else runner.exact_trace(runner.read_regular(trace_event,8+64*4),[0],set(range(len(LABELS))))
        if trace_event is not None: require(stat.S_IMODE(trace_event.stat().st_mode)==0o600,"event mode")
        return {"case":"create-missing-parent","initial":"missing-parent","behavior":behavior,"event_open":event_open,
          "oracle":{"case":"create-missing-parent","initial":"missing-parent","exit":70,"published":False,**report},"ids":ids,
          "event_sha256": None if trace_event is None else sha(trace_event.read_bytes())}
BEHAVIOR_FIELDS=("exit","stdout","stderr","target","old_link","same_inode","injected_syscalls","mutations")
SYSCALL_CLASSES=frozenset(PATH_ARGS)|{"write","fsync","fdatasync"}
def fingerprint(value,raw_hex=False):
    # Diagnostic fingerprint only; not part of equality or case acceptance.
    if raw_hex and isinstance(value,str) and re.fullmatch(r"(?:[0-9a-f]{2})*",value):
        b=bytes.fromhex(value);kind="bytes"
    else:
        b=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode();kind="json"
    require(len(b)<=4*1024*1024,"diagnostic fingerprint too large")
    return {"kind":kind,"length_bytes":len(b),"sha256":sha(b)}
def syscall_class(value):
    op=value.get("op") if isinstance(value,dict) else value[0] if isinstance(value,list) and value else None
    return op if isinstance(op,str) and op in SYSCALL_CLASSES else "UNKNOWN"
def compare_diagnostic(a,b,rank):
    # All emitted identifiers are fixed fixture names/ranks or allowlisted field/syscall classes.
    fields=[]
    def add(field,left,right):
        row={"field":field,"original":fingerprint(left,field in {"stdout","stderr"}),"instrumented":fingerprint(right,field in {"stdout","stderr"})}
        if field in {"injected_syscalls","mutations"} and isinstance(left,list) and isinstance(right,list):
            idx=next((i for i,(x,y) in enumerate(zip(left,right)) if x!=y),min(len(left),len(right)))
            l=left[idx] if idx<len(left) else None;r=right[idx] if idx<len(right) else None
            row.update({"original_count":len(left),"instrumented_count":len(right),"first_index":idx,
                        "original_class":syscall_class(l),"instrumented_class":syscall_class(r),
                        "original_item":fingerprint(l),"instrumented_item":fingerprint(r)})
        fields.append(row)
    ai=(a.get("case"),a.get("initial"));bi=(b.get("case"),b.get("initial"))
    if ai!=bi:add("case_identity",ai,bi)
    x,y=a["behavior"],b["behavior"]
    if set(x)!=set(BEHAVIOR_FIELDS) or set(y)!=set(BEHAVIOR_FIELDS):add("behavior_schema",x,y)
    for k in BEHAVIOR_FIELDS:
        if (k in x)!=(k in y) or x.get(k)!=y.get(k):add(k,x.get(k),y.get(k))
    # Unknown extra-field value changes are hashed as a whole; do not emit their names.
    if not fields:add("behavior_schema",x,y)
    require(type(rank) is int and 0<=rank<21,"invalid fixture rank")
    return {"schema":"publication_comparison_failure_v1","status":"NATIVE_BEHAVIOR_SYSCALLS_DIFFER",
            "source_coverage_gate":GATE,"rank":rank,
            "case":ai[0] if ai[0] in EXPECTED else "UNKNOWN",
            "initial":ai[1] if ai[1] in {"existing","absent","missing-parent"} else "UNKNOWN",
            "other_case":bi[0] if bi[0] in EXPECTED else "UNKNOWN",
            "other_initial":bi[1] if bi[1] in {"existing","absent","missing-parent"} else "UNKNOWN",
            "fields":fields}
def compare(original, instrumented, failure_receipt=None):
    require(len(original)==len(instrumented)==21,"21 cases required")
    hits=set(); rows=[]
    for rank,(a,b) in enumerate(zip(original,instrumented,strict=True)):
        identical=(a["case"],a["initial"])==(b["case"],b["initial"]) and a["behavior"]==b["behavior"]
        if not identical and failure_receipt is not None:
            diagnostic=compare_diagnostic(a,b,rank)
            raw=json.dumps(diagnostic,sort_keys=True,separators=(",",":")).encode()+b"\n"
            require(len(raw)<=8192,"diagnostic receipt size")
            with failure_receipt.open("xb") as f:f.write(raw)
        require(identical,"native behavior/syscalls differ")
        expected=EXPECTED[a["case"]];require(b["ids"]==expected and a["ids"] is None,"ordered event mismatch")
        x,y=a["oracle"],b["oracle"]
        require(set(x)==set(y),"oracle fields differ")
        require(all(x[k]==y[k] for k in x if k not in {"mutation_attempts","renames","syncs"}),"oracle outcome differs")
        require(len(x["renames"])==len(y["renames"]) and len(x["syncs"])==len(y["syncs"]),"rename/sync count differs")
        require(a["event_open"] is None and bool(b["event_open"])==bool(expected),"missing/extra exact event open")
        if b["event_open"] is not None:
            event=dict(b["event_open"]); require(event.pop("op") in {"open","openat"} and event=={"path":"$EVENT_EXACT","flags":sorted(EVENT_FLAGS),"mode":"0600","rc":"FD_OPENED","errno":None,"injected":False},"event-open evidence drift")
        require(len(a["behavior"]["mutations"])==x["mutation_attempts"] and len(b["behavior"]["mutations"])+int(bool(expected))==y["mutation_attempts"],"unaccounted file mutation")
        require(y["mutation_attempts"]==x["mutation_attempts"]+int(bool(expected)),"unexpected sink/file mutation")
        require(bool(b["event_sha256"])==bool(expected),"event hash presence")
        hits.update(b["ids"])
        rows.append({"case":a["case"],"initial":a["initial"],"behavior":a["behavior"],
          "oracle_publication":x["published"],"event_open":b["event_open"],"events":[LABELS[i] for i in b["ids"]],"trace_sha256":b["event_sha256"]})
    require(hits==set(range(len(LABELS))),"missing/foreign source event")
    return {"observed":rows,"source_decision_expected":len(OUTCOME_IDS),"source_decision_observed":len(hits & OUTCOME_IDS),
            "nondecision_witnesses":[LABELS[i] for i in sorted(hits-OUTCOME_IDS)]}
def native_receipt(helper,raw):
    require(helper.TITLE=="B-min fixture native calibration","receipt helper drift")
    old=helper.TITLE;helper.TITLE=TITLE
    try: result=helper.verify_native_receipt(raw)
    finally: helper.TITLE=old
    require(result["status"]=="MATCHED_NATIVE_RECEIPT_FIELDS_NOT_PROVENANCE" and result["source_coverage_gate"]==GATE and result["engine"]=="native" and result["executed"]==1 and result["test"] in (TITLE,"blood.rewrite."+TITLE),"receipt selector")
    return result
def measure(a):
    require(os.environ.get("GITHUB_REPOSITORY")=="fegome90-cmd/compilador_clinico" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","authorized CI context required")
    context={k:os.environ[k] for k in ("GITHUB_REPOSITORY","GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA","GITHUB_JOB","EXPECTED_HEAD","BASE")}
    require(context["GITHUB_JOB"]=="publication-native" and re.fullmatch(r"[a-f0-9]{40}",context["EXPECTED_HEAD"]) and re.fullmatch(r"[a-f0-9]{40}",context["BASE"]) and re.fullmatch(r"[a-f0-9]{40}",context["GITHUB_SHA"]),"job identity drift")
    # GitHub workflow must checkout explicit immutable candidate, and verify actual scratch sources/receipt in same job.
    oracle=load(a.candidate/"publication_trace.py","exact_publication_oracle",ORACLE)
    for n,h in REUSE.items(): pinned(a.reuse/n,h)
    sys.path.insert(0,str(a.reuse))
    runner=load(a.reuse/"validate.py","exact_source_runner",REUSE["validate.py"])
    helper=load(a.reuse/"verify_fixture.py","exact_receipt",REUSE["verify_fixture.py"])
    require(runner.elf(a.compiler)==COMPILER_SHA,"compiler drift")
    orig,inst=runner.elf(a.original),runner.elf(a.instrumented)
    require(orig!=inst,"instrumented binary equals original")
    prep_raw=runner.read_regular(a.scratch/"prepare.json",65536)
    require(sha(prep_raw)==PREPARE_SHA,"prepare receipt drift")
    prep=helper.strict_json(prep_raw)
    def check_stage():
        require(sha(runner.read_regular(a.scratch/"prepare.json",65536))==PREPARE_SHA,"prepare receipt changed")
        for arm in ("original","instrumented"):
            files=prep[arm]; source_files={p.name for p in (a.scratch/arm).iterdir() if p.suffix in {".blood",".c"}}
            require(source_files==set(files),"unexpected staged source")
            actual={n:sha(runner.read_regular(a.scratch/arm/n,2*1024*1024)) for n in source_files}
            require(files==actual,"staged source drift")
        require(sha(runner.read_regular(a.scratch/"publication_native_tests.blood",65536))==prep["native_test_sha256"],"pure test drift")
        require(sha(runner.read_regular(a.staged_test,65536))==prep["native_test_sha256"],"actual staged native test drift")
        require(sha(runner.read_regular(a.scratch/"inventory.tsv",65536))==prep["inventory_sha256"],"inventory drift")
        require(blob((a.scratch/"original/publish.blood").read_bytes())==FROZEN_PUBLISH,"source attribution drift")
    check_stage()
    raw=runner.read_regular(a.receipt,1048576);receipt=native_receipt(helper,raw)
    witness=runner.audit_emitted_ir(a.ir,a.llvm);require(witness["direct_sink_calls"]>0,"no real FFI witness")
    with tempfile.TemporaryDirectory(prefix="r1-real-publication-events-") as logs, tempfile.TemporaryDirectory(prefix="r1-native-paired-") as work:
        event_dir=Path(logs);pairs=Path(work)
        baseline=run_existing(oracle,runner,a.original,None,pairs)
        baseline.append(create_missing_parent(oracle,runner,a.original,None,pairs))
        require(not list(pairs.iterdir()),"original paired roots not cleared")
        instrumented=run_existing(oracle,runner,a.instrumented,event_dir,pairs)
        instrumented.append(create_missing_parent(oracle,runner,a.instrumented,event_dir,pairs))
        require(not list(pairs.iterdir()),"instrumented paired roots not cleared")
        result=compare(baseline,instrumented,a.out.parent/"comparison-failure.private.json")
    check_stage()
    require(orig==runner.elf(a.original) and inst==runner.elf(a.instrumented) and runner.elf(a.compiler)==COMPILER_SHA,"binary drift")
    require(receipt==native_receipt(helper,runner.read_regular(a.receipt,1048576)) and witness==runner.audit_emitted_ir(a.ir,a.llvm),"receipt/IR drift")
    return {"status":"REAL_PUBLICATION_SOURCE_OUTCOMES_SCOPED_ONLY","context":context,"candidate":CANDIDATE,
     "source_blob":FROZEN_PUBLISH,"scope":"document_output.publish / frozen Linux x86_64 synthetic cases",
     "prepare_sha256":sha((a.scratch/"prepare.json").read_bytes()),"native_receipt":receipt,
     "compiler_sha256":COMPILER_SHA,"original_elf_sha256":orig,"instrumented_elf_sha256":inst,
     "ir_structure":witness,"source_coverage_gate":GATE,"prior_pr32_missing":["E_B:true"],
     "not_attributed":["std.sys.AtomicFile internal decisions (including Close)","all other R1 modules","persisted typed source map"],
     "promotion_eligible":False,"clinical_approved":False,**result}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("candidate","reuse","compiler","scratch","original","instrumented","receipt","staged-test","ir","llvm","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=measure(a)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2)
