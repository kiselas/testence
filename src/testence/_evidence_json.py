"""Decode structured evidence without silently choosing one of two answers."""

from __future__ import annotations

import json
import math
from typing import Any


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    parsed = dict(pairs)
    if len(parsed) != len(pairs):
        raise ValueError("ambiguous JSON")
    return parsed


def _invalid_constant(_: str) -> None:
    raise ValueError("non-JSON constant")


def _finite(value: str) -> float:
    # Exponent overflow (1e999) bypasses parse_constant and could prove any revision.
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number")
    return number


# Only the decoder is shared. Each observation parses its own response.
decode_evidence = json.JSONDecoder(
    object_pairs_hook=_unique, parse_constant=_invalid_constant, parse_float=_finite
).decode
