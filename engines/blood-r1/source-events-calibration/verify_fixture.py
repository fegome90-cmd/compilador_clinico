"""Pure fixture calibration guard; never executes Blood or starts a subprocess.

A native test receipt is acceptable only in the same authorized fresh CI job
that actually invoked the exact test and checked its process exit; a copied
JSON document is not execution proof. Static validation never implies PASS.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
import sys

TITLE = "B-min fixture native calibration"
SOURCE_SHA = "82e87e0a48e3005537c4a1b5ee988604add55b39941b4b3fb08e5a8a3eb3c84b"
GOLD_SHA = "44da086372b2ec02560d1b2924d59ef343912330581ec04b96ce50ecab5b6a40"
EXPECTED_FUNCTIONS = [
    ("same_line",173,251), ("negate",284,321), ("choose",350,398),
    ("elided",431,476), ("main",572,1393),
]
EXPECTED_UNIONS = [4,3,6,2,2,3,3,14]
EXPECTED_WIDTHS = [6,6,6,2,3,3,4,15]
HELPER_SUFFIX = b'''
extern service SourceProbeSink {
    fn hit(id: u32) = "blood_source_probe_b_hit"
}

priv fn source_probe_bool(false_id: u32, true_id: u32, value: bool) -> bool needs { SourceProbeSink } {
    SourceProbeSink.hit(if value { true_id } else { false_id })
    value
}

priv fn source_probe_arm(id: u32) needs { SourceProbeSink } {
    SourceProbeSink.hit(id)
}
'''


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def strict_json(raw):
    def reject_duplicates(pairs):
        out = {}
        for k,v in pairs:
            require(k not in out, "duplicate JSON key")
            out[k] = v
        return out
    def reject_constant(_):
        raise ValueError("nonfinite JSON constant")
    return json.loads(raw, object_pairs_hook=reject_duplicates, parse_constant=reject_constant)


def number(value, expected):
    return type(value) is int and value == expected


def literal(test_bytes, name):
    # The proposed test uses a single-line quoted Blood string. Only ordinary
    # escaped bytes and $$ (literal dollar) are admitted by this narrow checker.
    prefix = b"priv const " + name.encode() + b": str = "
    found = [line[len(prefix):] for line in test_bytes.splitlines() if line.startswith(prefix)]
    require(len(found)==1, "missing or duplicate test literal")
    escaped = json.loads(found[0])
    require(type(escaped) is str and all(len(run)%2==0 for run in re.findall(r"[$]+",escaped)),
            "nonliteral dollar/interpolation in fixture constant")
    return escaped.replace("$$","$").encode("utf-8")


def verify_static(source, golden_raw, test_source, rows, transformed):
    require(sha(source)==SOURCE_SHA and sha(golden_raw)==GOLD_SHA, "original fixture drift")
    require(literal(test_source,"CAL_ORIGINAL")==source, "full original literal differs")
    require(literal(test_source,"CAL_INVENTORY")==rows, "inventory literal differs")
    require(literal(test_source,"CAL_REWRITTEN")==transformed, "full rewrite literal differs")
    g = strict_json(golden_raw)
    require(g["source_sha256"]==SOURCE_SHA, "literal known-answer anchor mismatch")
    # Compare independent declared semantic spans and dense IDs with the exact
    # expected inventory; this is not an actual parser output or invented AST IDs.
    expected = []
    edits = []
    events = {}
    n = 0
    for fn,lo,hi in EXPECTED_FUNCTIONS:
        require(source[lo:lo+1]==b"{" and source[hi-1:hi]==b"}", "literal function bounds")
        expected.append(f"F\t{fn}\t{lo}\t{hi}")
        if fn == "main":
            edits.append((lo,hi,b"{ provide { SourceProbeSink } "+source[lo:hi]+b" }"))
            continue
        edits.append((lo,lo,b"needs { SourceProbeSink } "))
        for s in (s for s in g["sites"] if s["def"]==fn):
            start,end=s["byte_span"]
            require(lo < start < end < hi and source[start:end].decode()==s["expression"],"bad literal source span")
            if s["kind"]=="bool_leaf":
                require(s["outcomes"]==["false","true"], "unexpected Boolean outcomes")
                expected.append(f"B\t{fn}\t{start}\t{end}\t{n}\t{n+1}")
                edits.append((start,end,f"source_probe_bool({n}u32, {n+1}u32, ".encode()+source[start:end]+b")"))
                events[s["id"]+":false"]=n
                events[s["id"]+":true"]=n+1
                n += 2
            else:
                require(s["kind"]=="match_decision", "unexpected literal kind")
                expected.append(f"M\t{fn}\t{start}\t{end}\t{len(s['arms'])}")
                for i,arm in enumerate(s["arms"]):
                    a,b=arm["body_byte_span"]
                    require(arm["ordinal"]==i and start < a < b < end and source[a:b].decode()==arm["body"],"bad literal arm span")
                    require(s["outcomes"][i]==f"arm{i}","unexpected literal arm")
                    expected.append(f"A\t{fn}\t{i}\t{a}\t{b}\t{n}")
                    edits.append((a,b,f"{{ source_probe_arm({n}u32); ".encode()+source[a:b]+b" }"))
                    events[s["id"]+f":arm{i}"]=n
                    n += 1
    expected.append(f"END\t{n}")
    require(n==15 and len(events)==15 and set(events.values())==set(range(15)), "fixture outcome inventory differs")
    require(rows==("\n".join(expected)+"\n").encode(), "frozen inventory differs from independent known-answer")
    edits.append((len(source),len(source),HELPER_SUFFIX))
    out=bytearray()
    pos=0
    for lo,hi,replacement in sorted(edits,key=lambda e:(e[0],e[1])):
        require(pos <= lo <= hi <= len(source),"overlap/out-of-range literal edit")
        out.extend(source[pos:lo])
        out.extend(replacement)
        pos=hi
    out.extend(source[pos:])
    require(bytes(out)==transformed,"full expected rewrite differs from independent literal replay")
    require(len(g["cases"])==11 and len(g["suites"])==8,"fixture case/suite drift")
    for i,s in enumerate(g["suites"]):
        hits={ev for index in s["cases"] for ev in g["cases"][index]["expected_semantic_events"]}
        allowed={ev for ev in events if ev.split(":")[0] in s["scope"]}
        require(len(hits)==EXPECTED_UNIONS[i]==s["expected_hits"] and len(allowed)==EXPECTED_WIDTHS[i]==s["declared_outcomes"]
                and hits<=allowed and allowed-hits==set(s["missing"]), "literal suite differs")
    require(g["suites"][-1]["missing"]==["E_B:true"], "constant impossible outcome excluded")
    return {"status":"STATIC_LITERAL_CONTRACT_ONLY", "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING",
            "original_sha256":sha(source),"golden_sha256":sha(golden_raw),
            "test_source_sha256":sha(test_source),"inventory_literal_sha256":sha(rows),
            "transformed_literal_sha256":sha(transformed),
            "sites":len(g["sites"]),"fixture_outcomes":n,"labels":events,"cases":len(g["cases"]),"unions":EXPECTED_UNIONS}


def verify_native_receipt(raw):
    """Validate pinned JSON fields; caller must own exact invocation in fresh job.
    This deliberately does not certify an arbitrary external receipt.
    """
    require(0 < len(raw) <= 1_048_576,"native receipt size")
    doc=strict_json(raw)
    require(isinstance(doc,dict) and doc.get("route")=="query-v2" and doc.get("ok") is True
            and doc.get("listing") is False and doc.get("requested_engine")=="native"
            and doc.get("source")=="Default" and number(doc.get("search_seconds"),0)
            and doc.get("replay")=="", "expected actual default native test receipt")
    for k,v in {"listed":0,"picked":1,"executed":1,"cached":0,"passed":1,"failed":0,"skipped":0,
                "refused":0,"omitted":0,"exit_code":0}.items():
        require(number(doc.get(k),v),f"unexpected native test count {k}")
    require(doc.get("trace") is False and doc.get("refusals")==[] and doc.get("exclusions")==[], "native test refusal/trace/exclusions")
    choices=doc.get("choices")
    require(isinstance(choices,list) and len(choices)==1,"unexpected native test identity")
    row=choices[0]
    require(row.get("name") in (TITLE,"blood.rewrite."+TITLE) and row.get("engine")=="native"
            and row.get("cached") is False and row.get("refusal")=="" and number(row.get("cases"),1),
            "unexpected selected test")
    obs=row.get("observation")
    require(isinstance(obs,dict) and obs.get("engine")=="native" and number(obs.get("ran"),1)
            and obs.get("stop")=="Complete" and obs.get("budget_reached") is False
            and obs.get("cutover")=="" and obs.get("stdout")=="" and obs.get("stderr")=="",
            "missing actual native observation or unexpected output/cutover")
    # Pinned TestStop and K2Input derive std.Json as unrenamed unit strings.
    # Require both the exact native observation and the consistent reducer counts.
    return {"status":"MATCHED_NATIVE_RECEIPT_FIELDS_NOT_PROVENANCE",
            "source_coverage_gate":"BLOCKED_UNVERIFIED_SOURCE_MAPPING",
            "receipt_sha256":sha(raw),"test":row["name"],"engine":"native","executed":1}


def run_static(root):
    return verify_static(*( (root/p).read_bytes() for p in
        ("fixture/main.blood","fixture/known-answer.json","source_events_calibration_tests.blood",
         "fixture/expected-inventory.tsv","fixture/expected-rewritten.blood")))


if __name__=="__main__":
    require(len(sys.argv) in (2,3),"usage: verify_fixture.py BUNDLE [same-job-native-receipt.json]")
    report=run_static(Path(sys.argv[1]))
    if len(sys.argv)==3:
        report["receipt_fields"]=verify_native_receipt(Path(sys.argv[2]).read_bytes())
    print(json.dumps(report,sort_keys=True))
