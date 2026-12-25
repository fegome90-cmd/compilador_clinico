"""Reject ambiguous object members and non-JSON constants at input boundaries."""

import json
from typing import NoReturn


class StrictJSONError(ValueError):
    """Structural JSON rejection without including untrusted content."""


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise StrictJSONError("duplicate JSON object member")
        result[key] = value
    return result


def _reject_constant(_token: str) -> NoReturn:
    raise StrictJSONError("non-finite JSON constant")


def load_json(text: str) -> object:
    """Decode JSON without silently overwriting duplicate names or accepting extensions."""
    payload: object = json.loads(
        text, object_pairs_hook=_unique_object, parse_constant=_reject_constant
    )
    return payload
