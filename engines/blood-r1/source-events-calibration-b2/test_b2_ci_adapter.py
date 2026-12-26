"""Inert adapter controls; no subprocesses or native proof."""
import copy
import json
from pathlib import Path
import sys
import unittest

BUNDLE=Path(sys.argv.pop(1)).resolve(strict=True)
REUSE=Path(sys.argv.pop(1)).resolve(strict=True)
sys.path.insert(0,str(BUNDLE))
import run_b2_ci as a
OLD,RUNNER,LITERAL=a.load_helpers(BUNDLE,REUSE)

def synthetic(name=a.B2_TITLE):
    return dict(route="query-v2",ok=True,listing=False,requested_engine="native",source="Default",
          search_seconds=0,replay="",listed=0,picked=1,executed=1,cached=0,passed=1,failed=0,
          skipped=0,refused=0,omitted=0,exit_code=0,trace=False,refusals=[],exclusions=[],
          choices=[dict(name=name,engine="native",cached=False,refusal="",cases=1,
          observation=dict(engine="native",ran=1,stop="Complete",budget_reached=False,cutover="",stdout="",stderr=""))])

class AdapterChecks(unittest.TestCase):
    def test_identity_binding(self):
        self.assertEqual(OLD.TITLE,a.OLD_TITLE)
        for name in (a.B2_TITLE,"blood.rewrite."+a.B2_TITLE):
            doc=synthetic(name)
            self.assertEqual(a.bound_receipt(OLD,json.dumps(doc).encode())["test"],name)
            self.assertEqual(OLD.TITLE,a.OLD_TITLE)
        for name in (a.OLD_TITLE,"blood.rewrite."+a.OLD_TITLE,"foreign"):
            with self.assertRaises(ValueError): a.bound_receipt(OLD,json.dumps(synthetic(name)).encode())
            self.assertEqual(OLD.TITLE,a.OLD_TITLE)
    def test_strict_predicate_preserved(self):
        value=synthetic()
        top=[("cached",1),("executed",True),("passed",0),("requested_engine","vm"),("picked",0),
             ("listing",True),("refused",1),("exit_code",1),("choices",[]),("source","Search"),
             ("source",None),("search_seconds",1),("search_seconds",False),("replay","unexpected"),
             ("listed",1),("listed",False),("exclusions",[{"why":"excluded"}])]
        obs=[("engine","vm"),("ran",False),("cutover","fake"),("stdout","unwanted"),("stop","Failed"),
             ("stop","Timeout"),("stop",None),("stop","complete"),("stop",{"Complete":{}}),("stop","Skipped"),
             ("stop","Crash"),("stop","Gap"),("stop","Drift"),("budget_reached",True),("budget_reached",0),
             ("budget_reached",None)]
        for field,content in top:
            with self.assertRaises(ValueError):
                a.bound_receipt(OLD,json.dumps({**value,field:content}).encode())
        for field,content in obs:
            bad=copy.deepcopy(value)
            bad["choices"][0]["observation"][field]=content
            with self.assertRaises(ValueError): a.bound_receipt(OLD,json.dumps(bad).encode())
        for field in ("stop","budget_reached"):
            bad=copy.deepcopy(value)
            del bad["choices"][0]["observation"][field]
            with self.assertRaises(ValueError): a.bound_receipt(OLD,json.dumps(bad).encode())
        for field in ("source","search_seconds","replay","listed","exclusions"):
            bad=copy.deepcopy(value);del bad[field]
            with self.assertRaises(ValueError): a.bound_receipt(OLD,json.dumps(bad).encode())
        with self.assertRaises(ValueError): a.bound_receipt(OLD,b'{"ok":true,"ok":false}')
        self.assertEqual(OLD.TITLE,a.OLD_TITLE)
    def test_actual_literals_and_reused_pins(self):
        doc=a.golden(BUNDLE,OLD,LITERAL)
        self.assertEqual(len(doc["cases"]),5)
        self.assertEqual(doc["old_evidence"]["missing"],["E_B:true"])
        self.assertEqual(doc["labels"],LITERAL.LABELS)
    def test_native_coverage_gate_never_changes(self):
        self.assertEqual(a.COVERAGE_GATE,"BLOCKED_UNVERIFIED_SOURCE_MAPPING")
        self.assertEqual(a.PR32_MISSING,["E_B:true"])

if __name__ == "__main__":
    unittest.main()
