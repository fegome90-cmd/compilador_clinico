"""Compare the typed Blood mapper with Python on synthetic JSON records."""

import json
import struct
import subprocess
import unittest
from collections.abc import Iterator
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from clinical_compiler.adapters.contract import (
    ALLOWED_SOURCE_KINDS,
    CONTRACT,
    map_record,
)
from clinical_compiler.core.types import Certainty

HERE = Path(__file__).resolve().parent


def records() -> Iterator[object]:
    provenance = {"source_kind": "monitor", "source_ref": "r"}
    base = {"fact_id": "a", "field_id": "FC", "provenance": provenance, "raw_value": 75}
    for field in CONTRACT:
        for value in (
            None,
            True,
            False,
            0,
            -1,
            2**80,
            -(10**4299),
            0.0,
            -0.0,
            5e-324,
            1.25,
            float("nan"),
            float("inf"),
            float("-inf"),
            "",
            "120/80",
            "ñ🧪\n\x00",
            "\ud800",
            [],
            {"nested": [None]},
        ):
            yield dict(base, field_id=field, raw_value=value)
    for kind in sorted(ALLOWED_SOURCE_KINDS):
        for certainty in Certainty:
            yield dict(
                base,
                provenance=dict(provenance, source_kind=kind),
                source_asserted_certainty=certainty,
            )
    for size in range(4):
        for keys in combinations(base, size):
            yield {**{k: base[k] for k in keys}, "unknown": 1}
    for bad in (
        None,
        False,
        0,
        0.5,
        "",
        [],
        {},
        " ",
        "x'\n",
        "\"'\\",
        "🧪",
        "\udfff",
        "\t\r\x00\xa0\u200b\U000f0000",
    ):
        yield bad
        for key in ("fact_id", "field_id", "source_asserted_certainty", "provenance"):
            yield {**base, key: bad}
        for key in provenance:
            yield dict(base, provenance={**provenance, key: bad})
        if isinstance(bad, str):
            yield {**base, bad: 0}
    for prov in (
        {"source_ref": "r"},
        {"source_kind": "lab"},
        {"other": 1, "source_ref": "r"},
        {**provenance, "extra": 0},
    ):
        yield dict(base, provenance=prov)
    # Check first fault, including repr ordering rather than raw key ordering.
    for broken in (
        {"a": 1, "z'": 2, "fact_id": ""},
        {"fact_id": "", "field_id": 0},
        {"field_id": "other", "provenance": []},
        {"provenance": {"source_kind": None, "source_ref": ""}},
        {"source_asserted_certainty": None, "raw_value": True},
    ):
        yield {**base, **broken}
        yield dict(reversed({**base, **broken}.items()))


def expected(source: str) -> list[str]:
    result = map_record(json.loads(source))
    if result.diagnostic:
        return [result.diagnostic.code, result.diagnostic.message, ""]
    assert result.fact is not None
    fact = result.fact.fact
    value = fact.raw_value
    if value is None:
        raw = "N"
    elif type(value) is int:
        raw = "I" + str(value)
    elif type(value) is float:
        raw = "D" + str(int.from_bytes(struct.pack(">d", value), "big"))
    else:
        raw = "S" + value
    return [
        "OK",
        fact.fact_id,
        fact.field_id,
        fact.provenance.source_kind,
        fact.provenance.source_ref,
        fact.source_asserted_certainty or "",
        raw,
        "",
    ]


def probe(binary: Path, source: str) -> list[str]:
    data = subprocess.check_output([binary, source], timeout=3).decode().split("\n")
    if data[0] == "OK":
        data[1] = json.loads(data[1])
        data[4] = json.loads(data[4])
        if data[6].startswith("S"):
            data[6] = "S" + json.loads(data[6][1:])
    return data


class ContractParity(unittest.TestCase):
    def test_contract(self) -> None:
        sources = [json.dumps(r) for r in records()]
        sources.append(
            r'{"fact_id":"ñ","field_id":"TA","raw_value":false,"raw_\u0076alue":"🧪",'
            r'"provenance":{"source_kind":"lab","source_ref":"a"}}'
        )
        self.assertEqual(len(sources), 189)
        with TemporaryDirectory() as tmp:
            binary = Path(tmp) / "contract"
            subprocess.run(
                ["blood", "build", "contract_probe.main", "-o", binary],
                cwd=HERE,
                check=True,
            )
            for i, source in enumerate(sources):
                with self.subTest(i=i, source=source):
                    self.assertEqual(probe(binary, source), expected(source))


if __name__ == "__main__":
    unittest.main()
