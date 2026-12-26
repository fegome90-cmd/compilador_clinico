#!/usr/bin/env python3
"""Static B2 proposal consistency only. No native Blood was executed.
Receipt verification and actual execution remain the work of the existing
#32 same-job native harness, after review and authorization.
"""
from __future__ import annotations
import copy
import json
import re
import struct
from pathlib import Path
import hashlib
import unittest

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "fixture/main.blood"
TARGET = ROOT / "fixture/expected-rewritten.blood"
INVENTORY = ROOT / "fixture/expected-inventory.tsv"
ANSWERS = ROOT / "fixture/known-answer.json"
TEST = ROOT / "source_events_b2_native_tests.blood"
LABELS = ["P_FIRST:failure","P_FIRST:success","P_SECOND:failure","P_SECOND:success","T:normal","T:caught","T:propagated"]
MATRIX = [
    (["direct","0"], "90:1:21\n", [0]),
    (["direct","1"], "91:2:21\n", [1,2]),
    (["try","0"], "30:1:21\n", [0,5]),
    (["try","1"], "91:2:21\n", [1,2,6]),
    (["try","2"], "30:2:31\n", [1,3,4]),
]
NAMES = ["P_FIRST","P_SECOND","T","T_PROP","T_CAUGHT","T_RETHROW","DEFER","ERRDEFER"]

def git_blob(b: bytes) -> str:
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()

def decode_blood_fixture_literal(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 1
            assert i < len(s)
            out.append({"n":"\n","t":"\t","\\":"\\",'"':'"'}[s[i]])
        elif c == "$":
            i += 1
            assert i < len(s) and s[i] == "$"
            out.append("$")
        else:
            out.append(c)
        i += 1
    return "".join(out)

def replay(source: bytes, entries: list[dict]) -> bytes:
    cursor = 0
    out: list[bytes] = []
    seen = set()
    for entry in sorted(entries, key=lambda e: (e["lo"],e["hi"])):
        lo,hi,key = entry["lo"],entry["hi"],entry["key"]
        assert key not in seen
        seen.add(key)
        assert cursor <= lo <= hi <= len(source)
        assert source[lo:hi] == entry["text"].encode()
        out.extend([source[cursor:lo],entry["repl"].encode()])
        cursor = hi
    out.append(source[cursor:])
    return b"".join(out)

def trace_decode(raw: bytes) -> list[int]:
    assert raw[:8] == b"BPROBE1\n"
    assert len(raw) >= 8 and (len(raw)-8)%4==0 and len(raw)<=8+64*4
    ids = [x[0] for x in struct.iter_unpack("<I",raw[8:])]
    assert all(0 <= x < 7 for x in ids) # reuse sink's 15-slot bound; B2 only allows its 7 IDs
    return ids

def expected_trace(data: bytes, expected: list[int]) -> None:
    assert trace_decode(data) == expected

def validate(source: bytes, target: bytes, inventory: bytes, doc: dict, test: str) -> None:
    assert doc["schema"] == "blood-b2-native-new-fixed-fixture-v1"
    assert doc["authority"] == "STATIC_LITERAL_PROPOSAL_ONLY"
    assert doc["source_coverage_gate"] == "BLOCKED_UNVERIFIED_SOURCE_MAPPING"
    assert doc["fixture_status"] == "LITERALS_ONLY_NO_NATIVE_EXECUTION"
    assert doc["old_evidence"]["missing"] == ["E_B:true"]
    assert doc["old_evidence"]["run"] == 51882657882
    assert doc["labels"] == LABELS and doc["required_union"] == LABELS
    assert len(doc["cases"]) == 5
    for row, (argv, stdout, trace) in zip(doc["cases"], MATRIX, strict=True):
        assert set(row) == {"argv","exit","stdout","stderr","trace"}
        assert (row["argv"],row["exit"],row["stdout"],row["stderr"],row["trace"]) == (argv,0,stdout,"",trace)
    assert set().union(*(set(x["trace"]) for x in doc["cases"])) == set(range(7))
    rows = doc["ast_inventory"]
    assert [row["key"] for row in rows] == NAMES
    assert len({(row["lo"],row["hi"]) for row in rows}) == 8
    for row in rows:
        lo,hi = row["lo"],row["hi"]
        assert 0 <= lo < hi <= len(source)
        assert source[lo:hi] == row["text"].encode()
    exact_inventory = "".join(f'{row["key"]}\t{row["lo"]}\t{row["hi"]}\n' for row in rows).encode()
    assert inventory == exact_inventory
    assert replay(source,doc["edits"]) == target
    # Independent source literals embedded in the proposed upstream native test
    # must match all three separately stored files byte-for-byte.
    for name, expected in (("B2_ORIGINAL",source),("B2_INVENTORY",inventory),("B2_REWRITTEN",target)):
        m=re.findall(r'^priv const '+name+r': str = "(.*)"$',test,flags=re.M)
        assert len(m)==1 and decode_blood_fixture_literal(m[0]).encode() == expected
    assert git_blob((ROOT/"ordered_counter.c").read_bytes()) == doc["pinned_reuse"]["ordered_counter.c"]
    assert target.count(b"SourceProbeSink.hit(") == 7
    assert [int(v) for v in re.findall(rb"SourceProbeSink.hit\(([0-9]+)u32\)",target)] == list(range(7))
    for fixture in (source,target):
        assert fixture.count(b"assert cleanup.len() == 2\n") == 1
        assert fixture.index(b"assert cleanup.len() == 2\n") < fixture.index(b"std.sys.Stdio.write_out")
    assert source.count(b"cleanup.push(") == target.count(b"cleanup.push(") == 3
    assert source.count(b"first(mode, mut calls)?") == target.count(b"first(mode, mut calls)?") == 1
    assert source.count(b"second(mode, mut calls)?") == target.count(b"second(mode, mut calls)?") == 1

class StaticChecks(unittest.TestCase):
    def data(self):
        return SOURCE.read_bytes(), TARGET.read_bytes(), INVENTORY.read_bytes(), json.loads(ANSWERS.read_bytes()), TEST.read_text()
    def test_exact_static(self):
        validate(*self.data())
    def test_rejects_mutated_inputs(self):
        src,tgt,inv,doc,test = self.data()
        for source,target,inventory in [(src+b" ",tgt,inv),(src,tgt+b" ",inv),(src,tgt,inv+b" ")]:
            with self.assertRaises((AssertionError,ValueError,KeyError)): validate(source,target,inventory,doc,test)
    def test_rejects_mutated_evidence(self):
        src,tgt,inv,doc,test = self.data()
        mutations = [
            lambda x: x["old_evidence"].update(missing=[]),
            lambda x: x.update(source_coverage_gate="PASS"),
            lambda x: x["cases"][0].update(trace=[0,2]),
            lambda x: x["cases"][1].update(trace=[2,1]),
            lambda x: x["cases"][2].update(stdout="30:1:12\n"),
            lambda x: x["cases"][4].update(trace=[1,3,7]),
            lambda x: x["ast_inventory"][1].update(lo=x["ast_inventory"][0]["lo"]),
            lambda x: x["edits"][2].update(repl=""),
        ]
        for mutate in mutations:
            bad=copy.deepcopy(doc)
            mutate(bad)
            with self.assertRaises((AssertionError,ValueError,KeyError)): validate(src,tgt,inv,bad,test)
    def test_trace_parser_and_order(self):
        for _,_,ids in MATRIX:
            data=b"BPROBE1\n"+struct.pack("<"+"I"*len(ids),*ids)
            expected_trace(data,ids)
        for raw in (b"",b"BPROBE1\n\x01",b"BPROBE1\n"+struct.pack("<I",7),
                    b"BPROBE1\n"+struct.pack("<I",14),b"BPROBE1\n"+struct.pack("<I",0)*65):
            with self.assertRaises(AssertionError): trace_decode(raw)
        with self.assertRaises(AssertionError): expected_trace(b"BPROBE1\n"+struct.pack("<II",2,1),[1,2])

if __name__ == "__main__":
    unittest.main()
