"""Freeze the per-node declarations used by the offline timing comparison."""

from __future__ import annotations

import hashlib
import json
from operator import itemgetter
from typing import Any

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
