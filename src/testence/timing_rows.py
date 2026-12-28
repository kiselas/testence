"""Bounded counters for simultaneous UI observations. No selector data crosses this boundary."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .timing_polling import measured_ms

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


_COST = ("pauses", "timeouts", "late", "read_us", "pause_us")


def _valid_cost(
    measured: int,
    samples: int,
    pauses: int,
    timeouts: int,
    late: int,
    read_us: int,
    pause_us: int,
    *,
    unmatched: int,
    elapsed_us: int,
) -> bool:
    # Each complete observation except the last needs one intervening pause.
    # A final timeout or late reply requires one more pause and cannot match.
    if not all(
        type(n) is int and 0 <= n < 10**15 for n in (measured, samples, pauses, timeouts, late)
    ):
        return False
    return (
        0 < measured <= samples
        and samples - measured + timeouts + late <= pauses
        and pauses <= samples - measured + min(measured, unmatched)
        and type(read_us) is int
        and read_us >= 0
        and type(pause_us) is int
        and pause_us >= 0
        and (pauses > 0 or pause_us == 0)
        # One host duration rounded to 0.1 ms, two intervals to 1 us.
        and read_us + pause_us <= elapsed_us + 51 * measured
    )


def cost(entry: dict[str, Any], readings: tuple[int, int, int]) -> tuple[int, ...] | None:
    """Accept costs only alongside a validated row sample."""
    raw = entry.get("row_cost")
    ms = measured_ms(entry.get("ms"))
    if type(raw) is not tuple or len(raw) != len(_COST) or ms is None:
        return None
    if not _valid_cost(
        1,
        readings[0],
        *raw,
        unmatched=int(entry["condition"] != "matched"),
        elapsed_us=round(ms * 1000),
    ):
        return None
    return raw


def add_cost(group: dict[str, Any], samples: int, raw: tuple[int, ...]) -> None:
    if "row_cost" not in group:
        group["row_cost"] = dict.fromkeys(("measured", "samples", *_COST), 0)
    row = group["row_cost"]
    row["measured"] += 1
    row["samples"] += samples
    for name, value in zip(_COST, raw, strict=True):
        row[name] += value


def read_cost(group: dict[str, Any], successful: tuple[int, int] | None) -> bool:
    """The enclosing row and condition partitions have already been validated."""
    row = group["row_cost"]
    if not successful or not isinstance(row, dict) or row.keys() != {"measured", "samples", *_COST}:
        return False
    counts = group["row_samples"]
    unmatched = sum(
        group["conditions"].get(key, {}).get("n", 0) for key in ("mismatch", "ambiguous")
    )
    return (
        _valid_cost(**row, unmatched=unmatched, elapsed_us=successful[1] * 100)
        and row["measured"] <= counts["measured"]
        and row["samples"] - row["measured"] <= counts["samples"] - counts["measured"]
        and (row["measured"] < counts["measured"] or row["samples"] == counts["samples"])
    )


def cost_report(row: Counter[str], returned: int) -> dict[str, int | float]:
    return {
        "measured": row["measured"],
        "unmeasured": returned - row["measured"],
        "reads": row["samples"] + row["timeouts"] + row["late"],
        "timeouts": row["timeouts"],
        "late": row["late"],
        "pauses": row["pauses"],
        "read_ms": row["read_us"] / 1000,
        "pause_ms": row["pause_us"] / 1000,
    }
