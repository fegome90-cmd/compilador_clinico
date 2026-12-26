"""Inert controls for static fixture and native-receipt shape, never actual native proof."""
from __future__ import annotations
import copy
import json
from pathlib import Path
from verify_fixture import TITLE, verify_static, verify_native_receipt


def run(source, golden, test, rows, transformed):
    arguments=[source,golden,test,rows,transformed]
    result=verify_static(*arguments)
    negatives=[]
    for i in range(5):
        changed=arguments.copy()
        changed[i]+=b'\n' if i!=2 else b'\npriv const CAL_ORIGINAL: str = "duplicate"\n'
        try:
            verify_static(*changed)
        except ValueError:
            negatives.append(i)
        else:
            raise AssertionError(("unexpected pass",i))
    synthetic=dict(route="query-v2",ok=True,listing=False,requested_engine="native",source="Default",
                   search_seconds=0,replay="",listed=0,picked=1,
                   executed=1,cached=0,passed=1,failed=0,skipped=0,refused=0,omitted=0,exit_code=0,
                   trace=False,refusals=[],exclusions=[],choices=[dict(name=TITLE,engine="native",cached=False,
                   refusal="",cases=1,observation=dict(engine="native",ran=1,stop="Complete",budget_reached=False,cutover="",stdout="",stderr=""))])
    assert verify_native_receipt(json.dumps(synthetic).encode())["status"]=="MATCHED_NATIVE_RECEIPT_FIELDS_NOT_PROVENANCE"
    bad=[]
    for k,v in [("cached",1),("executed",True),("passed",0),("requested_engine","vm"),
                ("picked",0),("listing",True),("refused",1),("exit_code",1),("choices",[]),
                ("source","Search"),("source",None),("search_seconds",1),("search_seconds",False),
                ("replay","unexpected"),("listed",1),("listed",False),("exclusions",[{"why":"excluded"}])]:
        trial={**synthetic,k:v}
        try:
            verify_native_receipt(json.dumps(trial).encode())
        except ValueError:
            bad.append(k)
        else:
            raise AssertionError(k)
    for k,v in [("engine","vm"),("ran",False),("cutover","fake"),("stdout","unwanted"),
                ("stop","Failed"),("stop","Timeout"),("stop",None),("stop","complete"),
                ("stop",{"Complete":{}}),("stop","Skipped"),("stop","Crash"),("stop","Gap"),("stop","Drift"),
                ("budget_reached",True),("budget_reached",0),("budget_reached",None)]:
        trial=copy.deepcopy(synthetic)
        trial["choices"][0]["observation"][k]=v
        try:
            verify_native_receipt(json.dumps(trial).encode())
        except ValueError:
            bad.append("obs."+k)
        else:
            raise AssertionError(k)
    for k in ("stop","budget_reached"):
        trial=copy.deepcopy(synthetic)
        del trial["choices"][0]["observation"][k]
        try:
            verify_native_receipt(json.dumps(trial).encode())
        except ValueError:
            bad.append("missing.obs."+k)
        else:
            raise AssertionError(k)
    for k in ("source","search_seconds","replay","listed","exclusions"):
        trial=copy.deepcopy(synthetic)
        del trial[k]
        try:
            verify_native_receipt(json.dumps(trial).encode())
        except ValueError:
            bad.append("missing."+k)
        else:
            raise AssertionError(k)
    try:
        verify_native_receipt(b'{"ok":true,"ok":false}')
    except ValueError:
        bad.append("duplicate")
    else:
        raise AssertionError("duplicate")
    return {"static":result,"static_claim_mutation_rejections":len(negatives),
            "synthetic_receipt_rejections":len(bad),"synthetic_receipt_schema_control":"PASS_NOT_ACTUAL_NATIVE",
            "actual_blood":"NOT_RUN","source_gate":"BLOCKED"}


if __name__=="__main__":
    root=Path(__file__).resolve().parent
    print(json.dumps(run(*[(root/p).read_bytes() for p in
        ("fixture/main.blood","fixture/known-answer.json","source_events_calibration_tests.blood",
         "fixture/expected-inventory.tsv","fixture/expected-rewritten.blood")]),sort_keys=True))
