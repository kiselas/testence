"""Strict predicates for delivered text frames. No payloads in diagnostics."""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


def _validate(value: Any, depth: int = 0) -> None:
    if depth > 12:
        raise ValueError("fields is nested too deeply")
    if type(value) is dict:
        if not value or not all(isinstance(k, str) and k for k in value):
            raise ValueError("fields requires non-empty objects with string keys")
        for child in value.values():
            _validate(child, depth + 1)
    elif type(value) is list:
        for child in value:
            _validate(child, depth + 1)
    elif isinstance(value, float) and math.isfinite(value):
        return
    elif value is not None and type(value) not in (str, int, bool):
        raise ValueError("fields must contain JSON values")


def _matches(expected: Any, actual: Any) -> bool:
    # bool is an int in Python. A flag must never match a numeric object ID.
    if type(expected) is not type(actual):
        return False
    if isinstance(expected, dict):
        return all(k in actual and _matches(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(
            _matches(x, y) for x, y in zip(expected, actual, strict=True)
        )
    return bool(expected == actual)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    parsed = dict(pairs)
    if len(parsed) != len(pairs):
        raise ValueError("ambiguous JSON")
    return parsed


def _invalid_constant(_: str) -> None:
    raise ValueError("non-JSON constant")


_HEADER = re.compile(r"42(?:(/[^,]*),)?[0-9]*(?=\[)")
_DECODE = json.JSONDecoder(object_pairs_hook=_unique, parse_constant=_invalid_constant).decode


@dataclass(frozen=True, repr=False, kw_only=True)
class WsMatch:
    """Combine exact URL path, literal fragment and typed JSON or Socket.IO criteria."""

    payload_contains: str | None = None
    path: str | None = None
    fields: dict[str, Any] | None = None
    event: str | None = None
    namespace: str | None = None

    def __post_init__(self) -> None:
        for name in ("path", "payload_contains", "event", "namespace"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be a non-empty string")
        if self.path is not None and (
            not self.path.startswith("/") or "?" in self.path or "#" in self.path
        ):
            raise ValueError("path must start with / and exclude query and fragment")
        if self.namespace is not None and (
            self.event is None or not self.namespace.startswith("/") or "," in self.namespace
        ):
            raise ValueError("namespace requires event and a Socket.IO namespace starting with /")
        if self.fields is not None:
            if type(self.fields) is not dict:
                raise ValueError("fields must be a JSON object")
            _validate(self.fields)
            object.__setattr__(self, "fields", deepcopy(self.fields))
        if self.fields is None and self.payload_contains is None and self.event is None:
            raise ValueError("specify fields, event or payload_contains")

    def matches(self, frame: dict[str, Any]) -> bool:
        if frame.get("binary") or frame.get("truncated"):
            return False
        if self.path is not None and urlsplit(frame["url"]).path != self.path:
            return False
        payload = frame["payload"]
        if self.payload_contains is not None and self.payload_contains not in payload:
            return False
        if self.fields is None and self.event is None:
            return True
        if self.event is not None:
            # Engine.IO message, Socket.IO EVENT, optional namespace and ack ID.
            header = _HEADER.match(payload)
            if not header or (header[1] or "/") != (self.namespace or "/"):
                return False
            payload = payload[header.end() :]
        try:
            obj = _DECODE(payload)
        except (ValueError, RecursionError):
            return False
        if self.event is not None:
            if not isinstance(obj, list) or not obj or obj[0] != self.event:
                return False
            obj = obj[1] if len(obj) > 1 else None
        return self.fields is None or _matches(self.fields, obj)
