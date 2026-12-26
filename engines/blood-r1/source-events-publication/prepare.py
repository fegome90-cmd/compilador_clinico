"""Exact, test-only scratch rewrite of real publish.blood, not a generic coverage mapper."""
from __future__ import annotations
import argparse, hashlib, json, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
TITLE = "R1 publication actual source span calibration"
PUBLISH = "53bc5dcd650010c9c86c527d3281f896538ccd4a"
B2_TEST = "7984045faf1206e435f8ecf4a2d23cf0e1ce1c95"
B2_SINK = "4757ede8ab8da3979e33a84ce385bee36c05a48c"
ORACLE = "a49d01d3dbc34004a8e0bcd60c231d0f4878c7fb"
LABELS = ["P_CREATE:failure", "P_CREATE:success", "P_WRITE:failure", "P_WRITE:success",
          "T_WRITE:caught", "T_WRITE:normal", "M_PROBLEM:Some", "ABORT:completed",
          "M_PROBLEM:None", "P_COMMIT:failure", "P_COMMIT:success"]
OUTCOME_IDS = set(range(len(LABELS))) - {7}  # ABORT is an execution witness, not a decision outcome.
EXPECTED = {
    "clean": [1,3,5,8,10],
    "invalid-record": [], "invalid-policy": [], "portable-feed-depth-17": [],
    "portable-seed-depth-17": [], "portable-explicit-seed-absent": [],
    "write:error=ENOSPC:when=1": [1,2,4,6,7],
    "fsync:error=EIO:when=1": [1,3,5,8,9],
    "renameat:error=EIO:when=1": [1,3,5,8,9],
    "directory-sync-failure": [1,3,5,8,9],
    "create-missing-parent": [0],
}
def require(ok, message):
    if not ok: raise ValueError(message)
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def pinned(p, digest):
    require(p.is_file() and not p.is_symlink() and p.stat().st_size <= 2*1024*1024, "nonregular or oversized source")
    data=p.read_bytes(); require(blob(data)==digest,"source drift: "+p.name); return data
def once(s, needle):
    require(s.count(needle)==1,"source anchor absent/ambiguous: "+repr(needle))
    i=s.index(needle); return (i,i+len(needle))
def replacement(s, old, new):
    once(s,old);return s.replace(old,new)
def literal(text):
    # Input is frozen ASCII; Blood uses doubled dollar for literal interpolation.
    return json.dumps(text.replace("$","$$"),ensure_ascii=False)
def replay(s, edits):
    out=[]; i=0
    for lo,hi,new in sorted(edits):
        require(i<=lo<=hi<=len(s),"overlapping/out-of-range edits")
        out.extend([s[i:lo],new]);i=hi
    out.append(s[i:]);return "".join(out)
def rewrite(source):
    require(blob(source.encode())==PUBLISH and source.isascii(),"publish source drift")
    anchors={
      "CREATE": "std.sys.AtomicFile.create(path, 384u32)?",
      "WRITE": "std.sys.AtomicFile.write_all(staged, document)?",
      "TRY": "try {\n        std.sys.AtomicFile.write_all(staged, document)?\n        .None\n    } catch { e => .Some(e) }",
      "CAUGHT": ".Some(e)",
      "MATCH": "match problem {\n        .Some(e) => {\n            std.sys.AtomicFile.abort(move staged)\n            fail e\n        },\n        .None => std.sys.AtomicFile.commit_durable_staged(move staged, .Stable)?,\n    }",
      "SOME": "{\n            std.sys.AtomicFile.abort(move staged)\n            fail e\n        }",
      "ABORT": "std.sys.AtomicFile.abort(move staged)",
      "FAIL": "fail e",
      "COMMIT": "std.sys.AtomicFile.commit_durable_staged(move staged, .Stable)?",
    }
    # The only duplicate .Some(e) token is a pattern. Anchor the catch-arm expression to its parent.
    spans={k:once(source,v) for k,v in anchors.items() if k!="CAUGHT"}
    q=once(source,"e => .Some(e) }");spans["CAUGHT"]=(q[0]+len("e => "),q[1]-len(" }"))
    signature=once(source,"needs { std.sys.Fs }")
    create_after=once(source,"// 0600\n")[1]
    some,abort=spans["SOME"],spans["ABORT"]
    create,write,catch,commit=map(spans.__getitem__,("CREATE","WRITE","CAUGHT","COMMIT"))
    hit=lambda i: f"SourceProbeSink.hit({i}u32)"
    edits=[(*signature,"needs { std.sys.Fs, SourceProbeSink }"),
      (*create,"try { "+anchors["CREATE"]+" } catch { e => { "+hit(0)+"; fail e } }"),
      (create_after,create_after,"    "+hit(1)+"\n"),
      (write[1],write[1],"\n        "+hit(3)+"\n        "+hit(5)),
      (*catch,"{ "+hit(2)+"; "+hit(4)+"; .Some(e) }"),
      (some[0]+len("{\n"),some[0]+len("{\n"),"            "+hit(6)+"\n"),
      (abort[1],abort[1],"\n            "+hit(7)),
      (*commit,"{ "+hit(8)+"; try { "+anchors["COMMIT"]+"; "+hit(10)+" } catch { e => { "+hit(9)+"; fail e } } }"),
      (len(source),len(source),'\npub extern service SourceProbeSink {\n    fn hit(id: u32) = "blood_source_probe_b_hit"\n}\n')]
    return anchors,spans,edits,replay(source,edits)
def adjust_main(s):
    # Capability wiring only. run remains the same implementation; main is the sole provider.
    a="priv fn run(command: Command) -> u8 needs { std.sys.Fs, std.sys.Stdio }"
    s=replacement(s,a,a[:-2]+", document_output.SourceProbeSink }")
    a="pub fn main() needs { std.sys.Stdio, std.sys.Env, std.sys.Fs, std.sys.Process } fails { std.sys.IoError } {\n    let status = run(arguments(std.os.args()))?\n    std.sys.Process.exit(status)\n}"
    return replacement(s,a,a.replace("{\n    let status","{ provide { document_output.SourceProbeSink } {\n    let status")[:-1]+"} }")
def adjust_package(s):
    a="    caps: [.Fs, .Stdio, .Env, .Process]\n"
    return replacement(s,a,a+'    ffi: Ffi {\n        symbols: ["blood_source_probe_b_hit"]\n        common: Link { c_sources: ["ordered_counter.c"] }\n    }\n')
def lazy_sink(s):
    require(blob(s.encode())==B2_SINK,"sink drift")
    s=replacement(s,"#define SOURCE_PROBE_IDS 15u","#define SOURCE_PROBE_IDS 11u")
    s=replacement(s,"__attribute__((constructor))\n","")
    return replacement(s,"void blood_source_probe_b_hit(uint32_t id) {\n","void blood_source_probe_b_hit(uint32_t id) {\n    if (trace_fd < 0) start_trace();\n")
def native_test(source, helper):
    require(blob(helper.encode())==B2_TEST,"B2 helper drift")
    anchors,spans,edits,rewritten=rewrite(source)
    # Reuse successful B2 parsing/actual AST lookup helpers, with three extra AST kinds.
    helper=helper[:helper.index("priv fn b2_cleanup")]
    helper=replacement(helper,'.Try { .. } => kind == "try",','.Try { .. } => kind == "try",\n            .Match { .. } => kind == "match",\n            .DotCall { member, .. } => kind == "call" && member == "abort",\n            .Fail { .. } => kind == "fail",')
    names=["CREATE","WRITE","TRY","CAUGHT","MATCH","SOME","ABORT","FAIL","COMMIT"]
    inventory="".join(f"{n}\t{spans[n][0]}\t{spans[n][1]}\n" for n in names)
    ast_body="""
priv fn publication_inventory(text: str) -> str fails { Error } {
    let tree = b2_parse(text)?
    if tree.ns != "document_output" || tree.scopes.len() != 0 { fail b2_error("scope drift") }
    let body = b2_span(tree, b2_function(tree, "publish")?, text)?
    let create = b2_find(tree, text, "propagate", CREATE, body)?
    let tr = b2_find(tree, text, "try", TRY, body)?
    let .Try { body: try_body, arms: try_arms, pass_on } = tree.exprs[tr.index()].kind else { fail b2_error("try shape") }
    if pass_on || try_arms.len() != 1 || try_arms[0].guard is .Some(_) { fail b2_error("catch shape") }
    let tr_bounds = b2_span(tree, try_body, text)?
    let write = b2_find(tree, text, "propagate", WRITE, tr_bounds)?
    let caught = try_arms[0].body
    let mt = b2_find(tree, text, "match", MATCH, body)?
    let .Match { scrutinee, arms } = tree.exprs[mt.index()].kind else { fail b2_error("match shape") }
    if arms.len() != 2 || arms[0].guard is .Some(_) || arms[1].guard is .Some(_) { fail b2_error("match arms") }
    let scrut = b2_span(tree, scrutinee, text)?
    if text[scrut.lo.to_u64()..scrut.hi.to_u64()] != "problem" { fail b2_error("scrutinee") }
    let some = arms[0].body
    let some_bounds = b2_span(tree, some, text)?
    if !(tree.exprs[some.index()].kind is .Block { .. }) { fail b2_error("cleanup block") }
    let abort = b2_find(tree, text, "call", ABORT, some_bounds)?
    let failure = b2_find(tree, text, "fail", FAIL, some_bounds)?
    let commit = arms[1].body
    let propagated = [create, write, commit]
    let members = ["create", "write_all", "commit_durable_staged"]
    for i in 0u64..propagated.len() {
        let .Propagate { operand } = tree.exprs[propagated[i].index()].kind else { fail b2_error("not direct propagation") }
        let .DotCall { member, .. } = tree.exprs[operand.index()].kind else { fail b2_error("not direct dotted call") }
        if member != members[i] { fail b2_error("wrong publication member") }
    }
    let ids = [create, write, tr, caught, mt, some, abort, failure, commit]
    let names = ["CREATE","WRITE","TRY","CAUGHT","MATCH","SOME","ABORT","FAIL","COMMIT"]
    let rows = ""
    for i in 0u64..ids.len() {
        for j in 0u64..i {
            if ids[i].index() == ids[j].index() { fail b2_error("conflated source identity") }
        }
        let s = b2_span(tree, ids[i], text)?
        rows.push("${names[i]}\\t${s.lo}\\t${s.hi}\\n")
    }
    rows
}
"""
    consts="".join("priv const "+k+": str = "+literal(anchors[k])+"\n" for k in ("CREATE","WRITE","TRY","MATCH","ABORT","FAIL"))
    consts+="priv const ORIGINAL: str = "+literal(source)+"\npriv const EXPECTED: str = "+literal(rewritten)+"\npriv const INVENTORY: str = "+literal(inventory)+"\n"
    edits_literal=",\n".join(f"        SpanEdit {{ lo: {lo}u64, hi: {hi}u64, after: {literal(a)} }}" for lo,hi,a in edits)
    test=f'test "{TITLE}" {{\n    assert publication_inventory(ORIGINAL)? == INVENTORY\n    let edits: Vec<SpanEdit> = [\n{edits_literal}\n    ]\n    let rewritten = apply_span_edits(ORIGINAL, move edits)?\n    assert rewritten == EXPECTED\n    let _ = b2_parse(rewritten)?\n}}\n'
    return helper+ast_body+consts+test, inventory, rewritten
def prepare(candidate,b2,root):
    pins=json.loads((HERE/"pins.json").read_text())
    srcs=candidate/"native-r1-candidate";require(set(p.name for p in srcs.iterdir())==set(pins["pins"]),"package file inventory drift")
    raw={n:pinned(srcs/n,d) for n,d in pins["pins"].items()}
    pinned(candidate/"publication_trace.py",ORACLE)
    helper=pinned(b2/"source_events_b2_native_tests.blood",B2_TEST).decode()
    sink=pinned(b2/"ordered_counter.c",B2_SINK).decode()
    original=raw["publish.blood"].decode()
    test,inventory,rewritten=native_test(original,helper)
    new={**raw,"publish.blood":rewritten.encode(),"main.blood":adjust_main(raw["main.blood"].decode()).encode(),"package.blood":adjust_package(raw["package.blood"].decode()).encode(),"ordered_counter.c":lazy_sink(sink).encode()}
    require({n for n,v in raw.items() if v!=new[n]}=={"publish.blood","main.blood","package.blood"},"scratch rewrite scope drift")
    root.mkdir(mode=0o700)
    for name, files in [("original",raw),("instrumented",new)]:
        d=root/name;d.mkdir(mode=0o700)
        for n,v in files.items():(d/n).write_bytes(v)
    (root/"publication_native_tests.blood").write_text(test)
    (root/"inventory.tsv").write_text(inventory)
    report={"original":{n:sha(v) for n,v in raw.items()},"instrumented":{n:sha(v) for n,v in new.items()},"inventory_sha256":sha(inventory.encode()),"native_test_sha256":sha(test.encode()),"native_status":"NOT_RUN","coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING"}
    (root/"prepare.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n");return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--candidate",type=Path,required=True);p.add_argument("--b2",type=Path,required=True);p.add_argument("--scratch",type=Path,required=True)
    a=p.parse_args();print(json.dumps(prepare(a.candidate,a.b2,a.scratch),indent=2))
