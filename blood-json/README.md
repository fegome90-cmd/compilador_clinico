# Single-value JSON decoder

`record_json.decode(s: str) -> Value fails { Problem }` takes one already
decoded UTF-8 string, permits JSON whitespace and rejects trailing data.
Any JSON root is legal here. No line handling, clinical mapping or admission
decision is performed. Only the differential test uses Python.

- `Integer` carries exact signed decimal digits (normalizing -0 to 0).
  More than 4,300 digits excluding the sign fails with `IntegerLimit`.
- `Decimal` carries binary64, including signed zero, overflow to infinity and
  Python's NaN, Infinity and -Infinity extensions.
- `Text` and object keys use quoted JSON with every UTF-16 unit escaped
  (e.g. `"x"` becomes `"\u0078"`). This preserves lone surrogate escapes,
  without replacing them with U+FFFD. Object order follows first insertion;
  the last value wins, but every value must decode.
- A 995th nested array or object fails with `Depth`. This fixed ceiling
  approximates CPython 3.11's recursion budget, which varies by caller.
  Malformed input fails with `Syntax`. There is no separate byte limit;
  callers must bound input size and allow memory for the decoded tree.

Run here with Blood 0.0.23 and Python 3.11+ (default integer limit):

    blood check && blood test && blood lint
    python3 test_json.py -v

The test builds the probe in a temporary directory. Its single argument
is for synthetic cases only (OS argument length and NUL restrictions apply).
The 352 comparisons cover types, ordered keys, strings, exact float bits
and error classes, not end-to-end clinical output.

## Record contract

Pass the result of `record_json.decode` to `contract.map_record`. It returns a
`Fact` or fails with one `Fault` (code and message), without normalizing the
reading or assigning compiler certainty. Field, source kind and optional
assertion are plain vocabulary strings. The ID, source reference and TA text
keep the decoder's quoted UTF-16 representation; integers retain all digits.
Diagnostic quoting uses CPython 3.11's Unicode 14 printable boundaries;
newer Unicode assignments can change how non-ASCII errors are displayed.

Run `PYTHONPATH=../src python3 test_contract.py -v` here. The test builds
a separate probe and compares synthetic decoded records with Python's
`map_record`, not feed-level JSON errors or final documents.
