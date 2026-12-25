r"""Conformance linter — rendered bytes vs mode rules (tasks 3.4 + 3.5).

Sixth stage of the fixed pipeline order: validates the rendered
document BYTES against the ``NURSING_RECORD_TELEGRAPHIC`` mode's
conformance rules — the final gate before a document is accepted as
output. Pure and fail-closed — violations surface as diagnostics,
never as exceptions crossing the stage boundary (design M2.1); the
linter performs no I/O and never re-renders anything.

- Linter I/O (design §Module Map ``bytes vs mode rules`` and the
  sequence diagram ``lint bytes against mode rules``): consumes the
  rendered ``bytes`` plus the ``document_mode`` whose rules apply, and
  returns a ``StageResult`` admitting the SAME bytes only when they
  are lint-clean (determinism-rendering spec: only a lint-clean
  document is accepted as final); otherwise ``admitted`` is empty and
  every violated rule is enumerated as a ``LINT_FAILURE`` diagnostic
  (design D1).
- Defense-in-depth positioning (CRC-004 / unit P3-U2 flag): the
  linter validates BYTES, not IR structures — it is the net AFTER
  render. The renderer refuses line-break-carrying verbatim values and
  ``source_ref``\s at render time (P0-1 injection closure), but it
  does not police any other byte-level rule shape; and bytes can reach
  this stage from anywhere a StageResult[bytes] can be built — so
  catching rule-violating bytes remains THIS stage's ownership. The
  rule set is exactly the frozen mode rules plus the P0-1 hardening —
  no rule the renderer cannot produce cleanly, no weakening of the
  frozen invariants.
- Canonical-character parity (audit remediation ROUND 2, 2026-08-30):
  the renderer refuses to render ANY character of its frozen 67-codepoint
  ``CANONICAL_BREAKING_CHARACTERS`` set (C0 U+0000–U+001F, DEL U+007F,
  C1 U+0080–U+009F, U+2028, U+2029) in a value glyph or a
  ``source_ref`` — so rendered bytes containing any of them are
  impossible by construction and must lint as ``LINT_FAILURE``. The
  set is DUPLICATED here as :data:`LINTER_CANONICAL_BREAKING_CHARACTERS`
  (own constant, own module — an independent net never imports the
  renderer it polices); parity is pinned TEST-side. Only U+000A (the
  line separator itself, structurally excluded from a decoded line)
  and U+000D (dedicated global LF-only invariant) have their own
  coverage; every other character of the set fails the per-line scan
  with a deterministic ``U+XXXX`` message in line order.
- Frozen rule set (task 3.4 + design Determinism Mechanism #3 +
  P3-U2's frozen glyph vocabulary, to be committed by the first golden
  file at task 3.7):
  1. Byte invariants — UTF-8 decodable; LF-only (no ``CR`` byte);
     no trailing whitespace on any line; exactly one final newline.
  1b. Canonical-character parity — no decoded line contains any
     character of the frozen canonical-breaking set (audit
     remediation ROUND 2, 2026-08-30).
  2. Line grammar — every line matches
     ``{field}: {glyph} [{missingness}] [{source_kind} {source_ref}]``
     with the provenance segment REQUIRED on every assessed line and
     absent ONLY on the unassessed document-level line
     ``{field}: unknown [not_assessed]`` (P0-1 hardening: a
     provenance-less assessed line is the injection residue of a
     line-split value; the unassessed line carries no source). Lines
     parse right-anchored, so verbatim value glyphs may themselves
     contain ``[...]`` segments and ``: ``. A matched provenance
     segment must additionally carry a NON-EMPTY ``source_ref`` —
     ``[monitor ]`` (empty or whitespace-only ref; audit remediation
     2026-08-30) is provenance in name only and is rejected.
  3. Vocabulary tokens — ``field`` within the frozen input contract
     (design D5 explicitly allows linter → adapters.contract);
     ``missingness`` within the ``Missingness`` taxonomy;
     ``source_kind`` within the frozen feed vocabulary.
  4. Glyph/missingness consistency — ``missing`` / ``not_applicable``
     render the taxonomy's own words, the unassessed family renders
     the explicit ``unknown``; ``PRESENT`` glyphs are unrestricted
     verbatim values (an empty string or a value spelling ``missing``
     is contract-admissible and therefore lint-clean).
  5. Cross-line state (P0-1 hardening) — each field token at most
     once per document: the telegraphic mode is one line per field,
     and a repeated field line is the residue of an injected clinical
     line (normalization yields at most one canonical fact per field,
     so pipeline output can never produce this; the rule guards
     hand-built/corrupt bytes). Every line-clean document must contain
     exactly the contract fields in codepoint order. This completeness
     check runs only after line checks, avoiding cascading diagnostics
     on malformed or duplicated lines.
- FC-11 (task 3.5, linter half): the corpus class is "rendered output
  violates a mode conformance rule", exercised via injected violating
  bytes — one dedicated fixture per rule family (mutation-sensitive
  net: removing or weakening any rule fails at least one test).
- Unknown document mode: fail-closed with this stage's only mapped
  code, ``LINT_FAILURE`` — without known rules nothing can be
  validated, so nothing is accepted (unknown modes were already
  blocked at selection; this is defense-in-depth, FLAGGED).
- Mode vocabulary placement (P3-U1 flag, carried): the mode constants
  cannot be imported from ``passes/document_selection.py`` (design D5
  — linter never imports passes) and no frozen shared home exists
  (``pipeline_types.py`` is a frozen Phase-1 unit; core is frozen), so
  the constant is declared here, value-identical. FLAGGED for owner
  review.
- The glyph/missingness table is deliberately DUPLICATED from the
  renderer's frozen vocabulary rather than imported: the linter must
  stay an independent net — importing renderer internals would let a
  renderer bug validate itself. FLAGGED (duplication is the price of
  independence).

Determinism (design Determinism Mechanism): no time/locale/random/
env dependence; checks run in a fixed order (mode, byte invariants,
then lines ascending — within a line: trailing whitespace, grammar,
vocabulary, provenance-segment non-emptiness, canonical-breaking-
character parity LAST; after each line: the
cross-line one-line-per-field rule)
so identical bytes yield byte-identical diagnostics.
This stage never imports ``pipeline`` or ``passes`` (D5); its stage
contract comes from :mod:`clinical_compiler.pipeline_types`.
"""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from clinical_compiler.adapters.contract import ALLOWED_SOURCE_KINDS, CONTRACT
from clinical_compiler.core.diagnostics import Diagnostic, DiagnosticCode
from clinical_compiler.core.types import Missingness
from clinical_compiler.pipeline_types import StageResult

__all__ = ["LINTER_CANONICAL_BREAKING_CHARACTERS", "lint_conformance"]

_NURSING_RECORD_TELEGRAPHIC: Final[str] = "NURSING_RECORD_TELEGRAPHIC"
_SUPPORTED_MODES: Final[tuple[str, ...]] = (_NURSING_RECORD_TELEGRAPHIC,)

_UNASSESSED_GLYPH: Final[str] = "unknown"

# Canonical-breaking character parity net (audit remediation ROUND 2,
# 2026-08-30): the EXPLICIT FROZEN 67-codepoint set of every character
# the renderer refuses to place in the canonical bytes — C0 controls
# U+0000–U+001F, DEL U+007F, C1 controls U+0080–U+009F (incl. NEL
# U+0085), LINE SEPARATOR U+2028, PARAGRAPH SEPARATOR U+2029. Frozen as
# literal codepoints — deliberately NOT derived from ``unicodedata``
# (whose tables vary across Python versions) — so identical bytes lint
# identically on every interpreter. Deliberately DUPLICATED from the
# renderer's ``CANONICAL_BREAKING_CHARACTERS`` (same 67 codepoints,
# different constant, different module): the linter is an INDEPENDENT
# net AFTER render — importing renderer internals would let a renderer
# bug validate itself (the established duplication pattern, like the
# glyph vocabulary below). Parity is pinned TEST-side (tests may import
# both constants; production may not — D5).
_FORBIDDEN_LINE_CODEPOINT_ORDS: Final[tuple[int, ...]] = (
    *range(0x0020),  # C0 controls U+0000–U+001F
    0x007F,
    *range(0x0080, 0x00A0),  # C1 controls U+0080–U+009F
    0x2028,
    0x2029,
)
LINTER_CANONICAL_BREAKING_CHARACTERS: Final[frozenset[str]] = frozenset(
    chr(codepoint) for codepoint in _FORBIDDEN_LINE_CODEPOINT_ORDS
)

# Glyph/missingness consistency table (the renderer's frozen vocabulary,
# duplicated on purpose — see module docstring). PRESENT is absent: its
# glyphs are unrestricted verbatim values.
_FIXED_GLYPHS: Final[Mapping[Missingness, str]] = MappingProxyType(
    {
        Missingness.MISSING: "missing",
        Missingness.NOT_APPLICABLE: "not_applicable",
        Missingness.UNKNOWN: _UNASSESSED_GLYPH,
        Missingness.NOT_ASSESSED: _UNASSESSED_GLYPH,
    }
)
_MISSINGNESS_TOKENS: Final[frozenset[str]] = frozenset(
    token.value for token in Missingness
)
_CONTRACT_FIELDS: Final[frozenset[str]] = frozenset(CONTRACT.keys())

# Telegraphic line grammar, matched right-anchored: the LAST bracket
# groups are the missingness and provenance segments, so glyphs may
# contain brackets/colons verbatim.
_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<field>[^:\s]+): (?P<glyph>.*)"
    r" \[(?P<missingness>[a-z_]+)\]"
    r"(?: \[(?P<source_kind>[^\s\]]+) (?P<source_ref>.*)\])?$"
)


def _check_line(line: str, number: int) -> tuple[list[Diagnostic], str | None]:
    """Lint one decoded line, enumerating every rule it violates.

    Checks run in a fixed order — trailing whitespace, the line grammar
    and its vocabulary/consistency/provenance rules, then the
    canonical-breaking-character parity scan LAST — so identical lines
    yield identical diagnostics in identical order and every
    pre-existing enumeration is preserved byte-for-byte (the parity
    rule only ever APPENDS). Returns the diagnostics plus the line's
    field token (``None`` when the grammar does not match) so the
    caller can enforce the cross-line one-line-per-field rule.
    """
    diagnostics: list[Diagnostic] = []

    if line != line.rstrip():
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: trailing whitespace is forbidden",
            )
        )

    match = _LINE_RE.match(line)
    if match is None:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: does not match the telegraphic line grammar",
            )
        )
        return diagnostics, None

    field: str = match.group("field")
    if field not in _CONTRACT_FIELDS:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: field {field!r} is outside the frozen"
                " contract vocabulary",
            )
        )

    token: str = match.group("missingness")
    source_kind: str | None = match.group("source_kind")
    source_ref: str | None = match.group("source_ref")
    if token not in _MISSINGNESS_TOKENS:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: missingness token {token!r} is outside"
                " the frozen taxonomy",
            )
        )
    else:
        glyph: str = match.group("glyph")
        expected = _FIXED_GLYPHS.get(Missingness(token))
        if expected is not None and glyph != expected:
            diagnostics.append(
                Diagnostic(
                    DiagnosticCode.LINT_FAILURE,
                    f"line {number}: glyph {glyph!r} does not match the"
                    f" required glyph {expected!r} for missingness"
                    f" {token!r}",
                )
            )
        if Missingness(token) is Missingness.NOT_ASSESSED:
            if source_kind is not None:
                diagnostics.append(
                    Diagnostic(
                        DiagnosticCode.LINT_FAILURE,
                        f"line {number}: not_assessed must not carry provenance",
                    )
                )
        elif source_kind is None:
            diagnostics.append(
                Diagnostic(
                    DiagnosticCode.LINT_FAILURE,
                    f"line {number}: missingness {token!r} requires a"
                    " provenance segment — only the unassessed"
                    " [not_assessed] line carries no source (P0-1)",
                )
            )

    if source_kind is not None and source_kind not in ALLOWED_SOURCE_KINDS:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: source_kind {source_kind!r} is outside"
                " the frozen source vocabulary",
            )
        )

    if source_ref is not None and not source_ref.strip():
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: provenance source_ref is empty or"
                " whitespace-only — an assessed line must carry"
                " non-empty provenance (audit remediation 2026-08-30)",
            )
        )

    # Canonical-breaking-character parity (audit remediation ROUND 2,
    # 2026-08-30): any character of the frozen set inside a decoded
    # line means the bytes could not have come from the renderer — it
    # refuses every such character (RENDER_ERROR) in values AND
    # source_refs — so the line is linted as the injection residue it
    # is. U+000A is skipped: it IS the line separator and can never
    # appear inside a decoded line (the split-line fragments it yields
    # are blocked by the grammar and one-line-per-field rules). U+000D
    # is skipped here only because it keeps its dedicated global
    # LF-only invariant in :func:`lint_conformance` — a per-line CR
    # diagnostic would double-enumerate and disturb the frozen
    # enumeration order. The scan runs LAST within a line (fixed
    # order, documented in the docstring) and names the FIRST
    # (leftmost) violating character — identical lines name identical
    # codepoints.
    breaker = None
    for character in line:
        if character in LINTER_CANONICAL_BREAKING_CHARACTERS and character not in (
            "\n",
            "\r",
        ):
            breaker = character
            break
    if breaker is not None:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                f"line {number}: contains canonical-breaking character"
                f" U+{ord(breaker):04X} — no canonical single-line"
                " rendering exists for a document line (canonical-char"
                " parity, audit remediation 2026-08-30)",
            )
        )

    return diagnostics, field


def lint_conformance(document: bytes, document_mode: str) -> StageResult[bytes]:
    """Validate rendered document bytes against the mode's rules.

    Runs the frozen rule set over the bytes — byte invariants first
    (exactly one final newline, LF-only, UTF-8 decodable), then every
    line in order (trailing whitespace, line grammar, vocabulary
    tokens, glyph/missingness consistency, provenance requirement,
    provenance-segment non-emptiness), with the cross-line
    one-line-per-field rule enforced in line order
    — enumerating one ``LINT_FAILURE`` per violated rule (design D1).

    Args:
        document: The rendered document bytes to validate.
        document_mode: The document mode whose conformance rules
            apply; R1 supports only ``NURSING_RECORD_TELEGRAPHIC``.

    Returns:
        A ``StageResult`` admitting the same bytes when lint-clean
        (only lint-clean output is accepted as final); otherwise the
        admitted tuple is empty and every violation is enumerated as a
        ``LINT_FAILURE`` diagnostic. Never raises (design M2.1).
    """
    if document_mode not in _SUPPORTED_MODES:
        return StageResult(
            admitted=(),
            diagnostics=(
                Diagnostic(
                    DiagnosticCode.LINT_FAILURE,
                    f"unknown document mode {document_mode!r} — no"
                    " conformance rules are available to validate"
                    " against",
                ),
            ),
        )

    diagnostics: list[Diagnostic] = []

    if not document.endswith(b"\n") or document.endswith(b"\n\n"):
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                "document does not end with exactly one final newline",
            )
        )
    if b"\r" in document:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                "document contains a carriage return — mode output is LF-only",
            )
        )

    try:
        text = document.decode("utf-8")
    except UnicodeDecodeError:
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                "document bytes are not valid UTF-8",
            )
        )
        return StageResult(admitted=(), diagnostics=tuple(diagnostics))

    lines = text.split("\n")
    if document.endswith(b"\n"):
        lines = lines[:-1]
    seen_fields: set[str] = set()
    ordered_fields: list[str] = []
    for number, line in enumerate(lines, start=1):
        line_diagnostics, field = _check_line(line, number)
        diagnostics.extend(line_diagnostics)
        if field is not None:
            if field in seen_fields:
                diagnostics.append(
                    Diagnostic(
                        DiagnosticCode.LINT_FAILURE,
                        f"line {number}: field {field!r} appears more"
                        " than once — one line per field (P0-1)",
                    )
                )
            seen_fields.add(field)
            ordered_fields.append(field)

    if not diagnostics and ordered_fields != sorted(_CONTRACT_FIELDS):
        diagnostics.append(
            Diagnostic(
                DiagnosticCode.LINT_FAILURE,
                "document must contain each contract field exactly once"
                " in codepoint order",
            )
        )
    if diagnostics:
        return StageResult(admitted=(), diagnostics=tuple(diagnostics))
    return StageResult(admitted=(document,), diagnostics=())
