"""Compare one synthetic JSON value at a time against CPython json.loads."""

import json
import random
import struct
import subprocess
import sys
import unittest
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def tokens(v: object) -> Iterator[str]:
    if v is None:
        yield "N"
    elif type(v) is bool:
        yield "T" if v else "F"
    elif type(v) is int:
        yield "I" + str(v)
    elif type(v) is float:
        yield "D" + str(int.from_bytes(struct.pack(">d", v), "big"))
    elif type(v) is str:
        yield "S" + v
    elif type(v) is list:
        yield "["
        for x in v:
            yield from tokens(x)
        yield "]"
    elif isinstance(v, dict):
        yield "{"
        for k, x in v.items():
            yield "K" + k
            yield from tokens(x)
        yield "}"
    else:
        raise TypeError(type(v))


def reference(s: str) -> list[str]:
    try:
        return list(tokens(json.loads(s)))
    except json.JSONDecodeError:
        return ["REJECT"]
    except (ValueError, RecursionError) as e:
        return [type(e).__name__]


def probe(binary: Path, s: str) -> list[str]:
    raw = subprocess.check_output([binary, s], timeout=3).decode("utf8")
    assert raw.endswith("\n")
    return [
        t[0] + json.loads(t[1:]) if t.startswith(("S", "K")) else t
        for t in raw[:-1].split("\n")
    ]


def record(x: str) -> str:
    return '{"value":' + x + "}"


def cases() -> Iterator[tuple[str, str]]:
    for x in [
        "true",
        "false",
        "null",
        "1",
        "1.0",
        "1e0",
        '"1"',
        '""',
        "[]",
        "{}",
        '[true,0,null,"",{"a":[false]}]',
    ]:
        yield "types", record(x)
    for x in [
        "null",
        "true",
        "42",
        '"x"',
        "[]",
        "{}",
        ' \t{"a":1} \r',
        '{"a":1,"b":true,"a":2}',
        r'{"x":0,"\u0078":1}',
        '{"obj":{"z":2,"z":null}}',
        '{"field_id":"temp","value":36.6,"unit":"°C"}',
    ]:
        yield "root_keys", x
    for x in [
        "0",
        "-0",
        "9007199254740993",
        "9223372036854775807",
        "-9223372036854775809",
        "18446744073709551616",
        "9" * 100,
        "9" * 4300,
        "9" * 4301,
    ]:
        yield "integer", record(x)
    for x in [
        "-0.0",
        "-0e20",
        "0.1",
        "0.1000000000000000055511151231257827021181583404541015625",
        "9007199254740993.0",
        "1.00000000000000011102230246251565404236316680908203125",
        "1.7976931348623157e308",
        "1.7976931348623159e308",
        "1e400",
        "-1e400",
        "5e-324",
        "2.2250738585072014e-308",
        "-1e-500",
        "1E+02",
    ]:
        yield "float", record(x)
    rng = random.Random(143)
    for _ in range(256):
        yield (
            "generated",
            record(
                f"{rng.choice(['', '-'])}{rng.randrange(1, 10**19)}.{rng.randrange(10**18):018}e{rng.randrange(-350, 311)}"
            ),
        )
    for x in ["NaN", "Infinity", "-Infinity"]:
        yield "constants", record(x)
    for x in [
        '"niño 🧪 漢字"',
        r'"\u00e9"',
        r'"e\u0301"',
        r'"\ud83e\uddea"',
        r'"\u0000\b\t\n\r\f\/\\\""',
        r'"\u2028\u2029"',
        r'"\ufffd"',
        r'"\uffff"',
        r'{"\ud83e\uddea":"🧪","é":1,"e\u0301":2}',
    ]:
        yield "unicode", record(x)
    for x in [r'"\ud800"', r'"\udfff"', r'"\ud800a"', r'{"\ud800":1,"�":2}']:
        yield "surrogate", record(x)
    for x in [
        "",
        "{",
        "{}{}",
        "{} trailing",
        "\ufeff{}",
        '{"a":1,}',
        "{a:2}",
        "{'a':1}",
        "[1,]",
        "[1 2]",
        "/*x*/{}",
        "\u00a0{}",
        '{"x":true "y":2}',
    ]:
        yield "invalid", x
    for x in [
        "01",
        "+1",
        "-",
        "1.",
        ".1",
        "1e",
        "1e+",
        "nan",
        "inf",
        "+Infinity",
        r'"\q"',
        r'"\u123"',
        r'"\ux000"',
        '"unclosed',
        '"raw\tcontrol"',
        "True",
        "NULL",
        "",
    ]:
        yield "invalid", record(x)
    for n in [127, 128, 129, 256]:
        yield "depth", "[" * n + "0" + "]" * n


class JsonParity(unittest.TestCase):
    def test_decoder(self) -> None:
        self.assertEqual(sys.get_int_max_str_digits(), 4300)
        corpus = list(cases())
        self.assertEqual(len(corpus), 352)
        with TemporaryDirectory() as tmp:
            binary = Path(tmp) / "probe"
            subprocess.run(["blood", "build", "-o", binary], cwd=HERE, check=True)
            for index, (group, source) in enumerate(corpus):
                with self.subTest(index=index, group=group):
                    self.assertEqual(probe(binary, source), reference(source))


if __name__ == "__main__":
    unittest.main()
