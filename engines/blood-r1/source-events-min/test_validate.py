"""Only synthetic boundary tests; actual Blood parser is tested in isolated CI."""
from pathlib import Path
import struct
import unittest

from validate import MAGIC, HELPERS, apply_edits, exact_trace, parse_inventory, original_inputs, verify_receipt, canonical, sha

FIXTURE = Path(__file__).resolve().parent / "fixture"


def fake_parser_rows(source: bytes, golden: dict) -> bytes:
    """An explicitly artificial TSV for validator unit testing, not the compiler output."""
    rows = []
    expr = 100
    next_id = 0
    for name in ("same_line", "negate", "choose", "elided", "main"):
        start = source.index(("pub fn " + name + "(").encode())
        if name == "main":
            body = source.index(b"fails { std.sys.IoError } {", start) + len(b"fails { std.sys.IoError } ")
        else:
            body = source.index(b"{", start)
        end = source.index(b"\n}\n", body) + 2
        rows.append(f"F\t{name}\t{body}\t{end}\t{start}\t{end}")
        for site in golden["sites"]:
            if site["def"] != name:
                continue
            lo, hi = site["byte_span"]
            if site["kind"] == "bool_leaf":
                rows.append(f"B\t{name}\t{lo}\t{hi}\t{expr}\t{next_id}\t{next_id+1}")
                expr += 1
                next_id += 2
            else:
                rows.append(f"M\t{name}\t{lo}\t{hi}\t{expr}\t{len(site['arms'])}")
                expr += 1
                for arm in site["arms"]:
                    a,b = arm["body_byte_span"]
                    rows.append(f"A\t{name}\t{arm['ordinal']}\t{a}\t{b}\t{expr}\t{next_id}")
                    expr += 1
                    next_id += 1
    return ("\n".join([*rows, f"END\t{next_id}"])+"\n").encode()


def trace(ids):
    return MAGIC + b"".join(struct.pack("<I", id) for id in ids)


class ProbeBoundaries(unittest.TestCase):
    def setUp(self):
        self.source, self.golden = original_inputs(FIXTURE)
        self.raw = fake_parser_rows(self.source, self.golden)
        self.inv = parse_inventory(self.source, self.raw, self.golden)

    def test_exact_scope_and_distinct_same_text_source_events(self):
        inv = self.inv
        self.assertEqual(len(inv["events"]), 15)
        self.assertEqual(inv["labels"]["S_B:true"], 3)
        self.assertEqual(inv["labels"]["S_C:true"], 5)
        self.assertNotEqual(inv["events"][2]["origin"]["byte_span"], inv["events"][4]["origin"]["byte_span"])
        self.assertNotEqual(inv["events"][8]["semantic_outcome_key"], inv["events"][9]["semantic_outcome_key"])

    def test_independent_replay_only_wraps_selected_leaves_and_arms(self):
        changed = apply_edits(self.source, self.inv["edits"])
        self.assertIn(b"source_probe_bool(2u32, 3u32, rhs(b, mut hits))", changed)
        self.assertIn(b"source_probe_bool(4u32, 5u32, rhs(b, mut hits))", changed)
        self.assertIn(b"0 => { source_probe_arm(8u32); 7u8 }", changed)
        self.assertIn(b"1 => { source_probe_arm(9u32); 7u8 }", changed)
        self.assertIn(b"source_probe_bool(13u32, 14u32, false)", changed)
        self.assertIn(b"provide { SourceProbeSink }", changed)
        self.assertTrue(changed.endswith(HELPERS))
        self.assertEqual(changed.count(b"needs { SourceProbeSink }"), 6)

    def test_reject_missing_offset_foreign_ast_or_duplicate_id_and_arm(self):
        rows = self.raw.decode().splitlines()
        b = next(i for i,x in enumerate(rows) if x.startswith("B\tsame_line"))
        arm = next(i for i,x in enumerate(rows) if x.startswith("A\tchoose"))
        elide = max(i for i,x in enumerate(rows) if x.startswith("B\telided"))
        mutations = []
        with self.assertRaises(ValueError):
            parse_inventory(self.source+b" ", self.raw, self.golden)
        def mutate(i, col, v):
            a = rows.copy()
            fields = a[i].split("\t")
            fields[col] = v
            a[i] = "\t".join(fields)
            return a
        mutations.append(mutate(b,2,"1"))       # wrong original range
        mutations.append(mutate(b,5,"1"))       # wrong dense ID
        mutations.append(mutate(b,1,"rhs"))     # foreign scope
        mutations.append(mutate(b+1,4,rows[b].split("\t")[4]))  # AST expr alias
        mutations.append(mutate(arm+1,2,"0"))   # repeated arm
        mutations.append(rows[:elide]+rows[elide+1:]) # optimizer cannot discard literal false site
        for a in mutations:
            with self.subTest(row=a[:2]), self.assertRaises(ValueError):
                parse_inventory(self.source, ("\n".join(a)+"\n").encode(), self.golden)

    def test_trace_order_catches_same_bitset_and_duplicate_markers(self):
        expected = [1,2,4]
        known = set(range(15))
        self.assertEqual(exact_trace(trace(expected), expected, known), expected)
        for sample in (trace([4,2,1]), trace([1,2,2,4]), trace([1,4]), trace([1,2,15]),
                       trace([1,2,4])[:-1], b"OLDTRACE"+trace(expected)[8:], trace([1]*65), b""):
            with self.subTest(sample=sample[:24]), self.assertRaises(ValueError):
                exact_trace(sample, expected, known)

    def test_all_eleven_literal_ordered_sequences_and_unions(self):
        labels = self.inv["labels"]
        reverse = {value:label for label,value in labels.items()}
        actual = []
        for case in self.golden["cases"]:
            ids = [labels[x] for x in case["expected_semantic_events"]]
            actual.append([reverse[id] for id in exact_trace(trace(ids),ids,set(reverse))])
        self.assertEqual(len(actual),11)
        for suite in self.golden["suites"]:
            hits = {x for i in suite["cases"] for x in actual[i]}
            allowed = {l for l in labels if l.split(":")[0] in suite["scope"]}
            self.assertEqual(len(hits),suite["expected_hits"])
            self.assertEqual(allowed-hits,set(suite["missing"]))
        self.assertIn("E_B:true", labels)
        self.assertNotIn("E_B:true", {x for case in actual for x in case})

    def test_receipt_binds_exact_current_build_not_same_count_substitute(self):
        original = {"inventory":"a", "binary":"one", "outcomes":15}
        raw = canonical(original)
        verify_receipt(raw,sha(raw),original,"different receipt")
        replacement = {"inventory":"b", "binary":"two", "outcomes":15}
        with self.assertRaises(ValueError):
            verify_receipt(raw,sha(raw),replacement,"mixed receipt")
        with self.assertRaises(ValueError):
            verify_receipt(canonical(replacement),sha(raw),replacement,"different receipt hash")

    def test_edits_reject_overlap_duplicates_and_bad_codepoints(self):
        for source, edits in ((b"abc",[(0,2,b"x"),(1,3,b"y")]),
                              (b"abc",[(1,1,b"x"),(1,1,b"y")]),
                              ("é".encode(),[(1,2,b"x")]),
                              (b"a\r\nb",[(2,2,b"x")])):
            with self.subTest(source=source), self.assertRaises(ValueError):
                apply_edits(source,edits)


if __name__ == "__main__":
    unittest.main()
