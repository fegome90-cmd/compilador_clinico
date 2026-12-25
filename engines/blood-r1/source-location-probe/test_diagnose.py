"""Synthetic boundary tests; not native Blood/LLVM execution."""
import json
from pathlib import Path
import unittest
import tarfile

from diagnose import ALL_OUTCOMES, load_golden, manifest_files, source_candidates
from probe import ProbeError
from safe_extract import validate_members


ROOT = Path(__file__).resolve().parent / "fixture"
GOLDEN = json.loads((ROOT / "known-answer.json").read_text())


def rows():
    return [
        {"id": i, "kind": "br", "shard": "0000-app.ll", "function": "synthetic", "block": i // 2,
         "branch_file": "main.blood", "line": 9, "column": 8 if i < 2 else 13,
         "outcome": "false" if i % 2 == 0 else "true"}
        for i in range(4)
    ]


class Calibrate(unittest.TestCase):
    def test_literal_ranges_and_expected_unions(self):
        gold = load_golden(ROOT)
        self.assertEqual([x["hit"] for x in gold["suites"]], [3, 1, 4])
        self.assertEqual(gold["cases"][0]["stdout"], "0:0\n")
        self.assertEqual(gold["cases"][2]["stdout"], "0:1\n")

    def test_exact_locations_can_only_make_candidate_labels(self):
        mapping = source_candidates({"edges": rows()}, GOLDEN)
        self.assertEqual(set(mapping), ALL_OUTCOMES)
        self.assertEqual(len(set(mapping.values())), 4)

    def test_inherited_line_or_merged_branch_is_not_mapping(self):
        for kind in ("column0", "same_column", "same_branch", "wrong_file", "wrong_polarity", "bool_id", "duplicate_id", "missing"):
            data = rows()
            if kind == "column0":
                data[2]["column"] = 0
            elif kind == "same_column":
                data[2]["column"] = data[3]["column"] = 8
            elif kind == "same_branch":
                data[2]["block"] = data[3]["block"] = 0
            elif kind == "wrong_file":
                data[2]["branch_file"] = "other.blood"
            elif kind == "wrong_polarity":
                data[3]["outcome"] = "false"
            elif kind == "bool_id":
                data[2]["id"] = True
            elif kind == "duplicate_id":
                data[2]["id"] = data[0]["id"]
            else:
                data.pop()
            with self.subTest(kind=kind):
                self.assertIsNone(source_candidates({"edges": data}, GOLDEN))

    def test_manifest_rejects_duplicates_and_unexpected_native_or_path(self):
        self.assertEqual(manifest_files("0000-a.ll 8 aa\n"), {"0000-a.ll": 8})
        for text in ("0000-a.ll 8 aa\n0000-a.ll 8 aa\n", "0000-../a.ll 8 aa\n",
                     "0000-a.ll 8 aa\nnative-src: x.c 8 aa\n", "9999-r1-coverage-counter.ll 8 aa\n"):
            with self.subTest(text=text), self.assertRaises(ProbeError):
                manifest_files(text)

    def test_archive_members_no_escape_links_duplicates_or_overflow(self):
        plain = tarfile.TarInfo("blood")
        plain.size = 10
        self.assertEqual(validate_members([plain]), [plain])
        link = tarfile.TarInfo("link")
        link.type = tarfile.SYMTYPE
        huge = tarfile.TarInfo("huge")
        huge.size = 4 * 1024**3 + 1
        for members in ([], [plain, plain], [tarfile.TarInfo("../escape")],
                        [tarfile.TarInfo("/absolute")], [link], [huge]):
            with self.subTest(members=members), self.assertRaises(ValueError):
                validate_members(members)


if __name__ == "__main__":
    unittest.main()
