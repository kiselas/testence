"""Bounded counters for simultaneous UI observations. No selector data crosses this boundary."""

from __future__ import annotations

from collections import Counter
from typing import Any

_KEYS = ("measured", "samples", "changes", "split")


def _valid(measured: int, samples: int, changes: int, split: int, mismatches: int) -> bool:
    return (
        all(type(n) is int and 0 <= n < 10**15 for n in (measured, samples, changes, split))
        and 0 < measured <= samples
        and changes <= samples - measured
        and split <= min(changes, measured, mismatches)
    )


def sample(entry: dict[str, Any]) -> tuple[int, int, int] | None:
    raw = entry.get("row_samples")
    condition = entry.get("condition")
    if (
        entry.get("op") != "observe_together"
        or entry.get("ok") is not True
        or condition not in ("matched", "mismatch", "ambiguous")
        or type(raw) is not tuple
        or len(raw) != 3
    ):
        return None
    samples, changes, split = raw
    if not _valid(1, samples, changes, split, int(condition == "mismatch")):
        return None
    if condition == "matched" and samples > 1 and not changes:
        return None
    return samples, changes, split


def add(group: dict[str, Any], raw: tuple[int, int, int]) -> None:
    if "row_samples" not in group:
        group["row_samples"] = dict.fromkeys(_KEYS, 0)
    row = group["row_samples"]
    samples, changes, split = raw
    row["measured"] += 1
    row["samples"] += samples
    row["changes"] += changes
    row["split"] += split


def read(op: str, group: dict[str, Any]) -> bool:
    """Called after the condition partition has reconciled with returned reads."""
    row = group["row_samples"]
    if op != "observe_together" or not isinstance(row, dict) or row.keys() != set(_KEYS):
        return False
    conditions = group.get("conditions", {})
    known = sum(part["n"] for key, part in conditions.items() if key != "unknown")
    mismatches = conditions.get("mismatch", {}).get("n", 0)
    if not _valid(**row, mismatches=mismatches) or row["measured"] > known:
        return False
    if (
        not mismatches
        and "ambiguous" not in conditions
        and row["samples"] > row["measured"]
        and not row["changes"]
    ):
        return False
    return True


def report(rows: Counter[str], returned: int) -> dict[str, int]:
    return {
        **rows,
        "unmeasured": returned - rows["measured"],
        "unchanged": rows["samples"] - rows["measured"] - rows["changes"],
    }
