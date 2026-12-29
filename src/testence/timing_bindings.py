"""Freeze the per-node declarations used by the offline timing comparison."""

from __future__ import annotations

import hashlib
import json
from operator import itemgetter
from typing import Any

from .assurance import _check_clock_operation

_FIELDS = (
    "project_id",
    "case_id",
    "variant_id",
    "parameters",
    "claims",
    "assertions",
    "plan_digest",
    "policy_digest",
)
_values = itemgetter(*_FIELDS)
_encode = json.JSONEncoder(
    allow_nan=False, sort_keys=True, ensure_ascii=False, separators=(",", ":")
).encode


def step_context(opening: Any, closing: Any) -> str | None:
    """Return a run-local token only if both operation edges agree."""
    if not isinstance(opening, dict) or "browser_context" not in opening:
        if not isinstance(closing, dict) or "browser_context" not in closing:
            return None
    elif isinstance(closing, dict):
        token = opening["browser_context"]
        if isinstance(token, str) and token.strip() and closing.get("browser_context") == token:
            return token
    raise ValueError("Invalid browser context on step boundaries")


def selection_mode(operation: Any) -> str | None:
    """Keep the public selection mode only, never the chosen option."""
    if not isinstance(operation, dict) or operation.get("method") != "select":
        return None
    by = operation.get("by")
    return by if isinstance(by, str) and by in ("value", "label") else "invalid"


OperationCache = dict[str, tuple[dict[str, str], dict[str, str], tuple[str, ...]]]


def valid_dispatch(status: Any, dispatch: Any) -> bool:
    if status == "ok":
        return dispatch == "returned"
    return status == "fail" and dispatch in ("not_called", "returned", "raised")


def operation_signature(
    opening: Any, closing: Any, status: Any, cache: OperationCache
) -> tuple[str, ...]:
    """Identity of a paired DSL call, excluding its run-local context token."""
    if not isinstance(opening, dict) or not isinstance(closing, dict):
        raise ValueError("Missing operation boundary")
    method = closing.get("method")
    if not isinstance(method, str):
        raise ValueError("Missing method")
    if status == "ok" and (prior := cache.get(method)) is not None:
        # Compare both complete dictionaries. Only validated strings qualify
        # for reuse, so numeric equality cannot mask a changed JSON type.
        if opening == prior[0] and closing == prior[1]:
            return prior[2]
    dispatch = closing.get("dispatch")
    if (
        not method.strip()
        or not isinstance(dispatch, str)
        or not valid_dispatch(status, dispatch)
        or opening != {**closing, "dispatch": "not_called"}
    ):
        raise ValueError("Inconsistent operation boundaries")
    producer = closing.get("producer", "")
    engine = closing.get("engine_type", "")
    if ("producer" in closing and (not isinstance(producer, str) or not producer.strip())) or (
        "engine_type" in closing and (not isinstance(engine, str) or not engine.strip())
    ):
        raise ValueError("Invalid producer or engine")
    # Most calls have only these four fields. Exact size also rejects unknown
    # metadata instead of treating it as if it did not affect the workload.
    size = 2 + bool(producer) + bool(engine) + ("browser_context" in closing)
    detail = ""
    if method == "upload":
        # A picker clear and a selection are distinct workloads. Equality of
        # the two dicts alone would let 0/1 stand in for false/true.
        if type(opening.get("has_paths")) is not bool or type(closing.get("has_paths")) is not bool:
            raise ValueError("Invalid upload mode")
        detail = "select" if closing["has_paths"] else "clear"
        size += 1
    elif method == "select":
        mode = selection_mode(closing)
        if mode not in ("label", "value"):
            raise ValueError("Missing selection mode")
        detail = mode
        size += 1
    elif method == "expect_together":
        group = closing.get("together")
        if not isinstance(group, str) or not group.strip():
            raise ValueError("Missing assertion group")
        detail = group
        size += 1
    elif method.startswith("clock_"):
        # Check both types because equal JSON values can be True and 1.
        _check_clock_operation(opening)
        _check_clock_operation(closing)
        detail = repr(closing.get("ticks", closing.get("preset")))
        size = len(closing)
    if len(closing) != size:
        raise ValueError("Unexpected operation metadata")
    result = method, dispatch, producer, engine, detail, status
    if (
        status == "ok"
        and method != "upload"
        and "browser_context" not in closing
        and len(cache) < 64
    ):
        # Clocks always carry a context and are never cached. Copy the
        # boundaries so a caller reusing a mutable event cannot alter them.
        cache[method] = (opening.copy(), closing.copy(), result)
    return result


def _binding(row: dict[str, Any]) -> tuple[Any, ...] | dict[str, Any]:
    try:
        # Fixed positions avoid sorting every complete pytest envelope.
        return _values(row)
    except KeyError:
        # A partial declaration remains an object, distinct from both a full
        # array and an explicitly null field.
        return {k: row[k] for k in _FIELDS if k in row}


def binding_digest(rows: list[dict[str, Any]]) -> str:
    """Compare by node ID across worker schedules. Never emit raw fields."""
    ordered = sorted(rows, key=lambda row: str(row.get("nodeid") or ""))
    count = 0
    digest = hashlib.sha256()
    # Batch small declarations without encoding a second full inventory.
    # Each batch is a complete JSON array. Keys are sorted recursively,
    # arrays retain their order and True, 1 and 1.0 remain distinct.
    for i in range(0, len(ordered), 64):
        batch = []
        for row in ordered[i : i + 64]:
            fields = _binding(row)
            if fields:
                batch.append((row.get("nodeid"), fields))
        if batch:
            digest.update(_encode(batch).encode("utf-8", "surrogatepass"))
            count += len(batch)
    if count and count != len(ordered):
        raise ValueError("partial collection bindings")
    return digest.hexdigest() if count else ""
