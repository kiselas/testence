"""Decode network evidence without accepting ambiguous values or exposing input."""

from __future__ import annotations

import json
import math
from threading import local
from typing import Any


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    parsed = dict(pairs)
    if len(parsed) != len(pairs):
        raise ValueError("ambiguous JSON")
    return parsed


def _invalid_constant(_: str) -> None:
    raise ValueError("non-JSON constant")


def _finite(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number")
    return number


class _Reader(local):
    def __init__(self) -> None:
        self.decode = json.JSONDecoder(
            object_pairs_hook=_unique, parse_constant=_invalid_constant, parse_float=_finite
        ).decode


_reader = _Reader()


def network_json(text: str | None, *, invalid: Any = None) -> Any:
    """Reuse only the decoder. Each public read gets an independent value."""
    if not isinstance(text, str) or not text:
        return invalid
    try:
        return _reader.decode(text)
    except (ValueError, RecursionError):
        return invalid
