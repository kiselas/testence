"""Separate successful engine calls from raised errors without guessing from test status."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any

from . import timing_deadlines, timing_visibility
from .profiling import OP_HINTS
from .timing_polling import measured_ms

# Neither the aggregate report nor a timing breakdown should reveal custom labels.
OPERATIONS = frozenset(OP_HINTS) | {
    "click",
    "fill",
    "goto",
    "navigate(spa)",
    "reload",
    "type",
    "check",
    "uncheck",
    "select_label",
    "hover",
    "drag",
    "new_page",
    "input_value",
    "expect_settled",
    "api.request",
    "wait_until_rendered(skipped)",
}
_OUTCOMES = ("ok", "failed", "unknown")
_CONDITIONS = ("matched", "mismatch", "ambiguous", "unknown")
_GROUPED = frozenset({"observe_together", "expect_table"})


def summarize_operations(ledger: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Use all top-level entries, including those outside the five slowest."""
    by_op: dict[str, dict[str, Any]] = {}
    for entry in ledger:
        group = by_op.setdefault(entry["op"], {"n": 0, "ms": 0.0, "outcomes": {}})
        ok = entry.get("ok")
        outcome = "ok" if ok is True else "failed" if ok is False else "unknown"
        part = group["outcomes"].setdefault(outcome, {"n": 0, "ms": 0.0})
        rows = [group, part]
        if "visibility_probes" in entry and (probes := timing_visibility.sample(entry)):
            timing_visibility.add(group, probes)
        if "confirmation" in entry and (sample := timing_deadlines.confirmation(entry)):
            limit, left = sample
            timing_deadlines.merge(group, "deadlines", limit, left, 1, int(left <= limit * 100))
        if entry["op"] in _GROUPED and ok is True:
            condition = entry.get("condition")
            if condition not in _CONDITIONS:
                condition = "unknown"
            rows.append(
                group.setdefault("conditions", {}).setdefault(condition, {"n": 0, "ms": 0.0})
            )
        for row in rows:
            row["ms"] = round(row["ms"] + entry["ms"], 1)
            row["n"] += 1
    return by_op


def _sample(row: Any) -> tuple[int, int] | None:
    if not isinstance(row, dict):
        return None
    n = row.get("n")
    ms = measured_ms(row.get("ms"))
    if type(n) is not int or not 0 < n < 10**15 or ms is None or ms != round(ms, 1):
        return None
    # The ledger is recorded to tenths of a millisecond.
    return n, round(ms * 10)


class WaitOutcomes:
    """Only publish a partition when both counts and durations reconcile."""

    def __init__(self) -> None:
        self.counts: Counter[tuple[str, str]] = Counter()
        self.tenths: Counter[tuple[str, str]] = Counter()
        self.conditions: Counter[str] = Counter()
        self.condition_tenths: Counter[str] = Counter()
        self.deadlines: dict[str, timing_deadlines.Summary] | None = {}
        self.visibility: Counter[str] | None = Counter()
        self.invalid = False

    def _read_conditions(self, group: dict[str, Any], ok: Any) -> bool:
        # A failed read has no trustworthy observation. Only partition the
        # returned calls, with explicit unknowns for pre-partition journals.
        if ok is None:
            return "conditions" not in group
        conditions = group.get("conditions", {"unknown": ok})
        if not isinstance(conditions, dict) or not conditions:
            return False
        n = duration = 0
        for reason, row in conditions.items():
            sample = _sample(row)
            if reason not in _CONDITIONS or sample is None:
                return False
            count, elapsed = sample
            self.conditions[reason] += count
            self.condition_tenths[reason] += elapsed
            n += count
            duration += elapsed
        return _sample(ok) == (n, duration)

    def observe(self, event: dict[str, Any]) -> None:
        groups = event.get("by_op")
        if not isinstance(groups, dict) or not groups:
            self.invalid = True
            return
        total_n = total_time = 0
        for op, group in groups.items():
            if not isinstance(group, dict):
                self.invalid = True
                return
            # Legacy top samples cannot account for the whole operation group.
            parts = group.get("outcomes", {"unknown": group})
            if not isinstance(parts, dict) or not parts:
                self.invalid = True
                return
            name = op if op in OPERATIONS else "other"
            if op in _GROUPED and not self._read_conditions(group, parts.get("ok")):
                self.invalid = True
                return
            n = duration = 0
            for key, part in parts.items():
                sample = _sample(part)
                if key not in _OUTCOMES or sample is None:
                    self.invalid = True
                    return
                count, elapsed = sample
                n += count
                duration += elapsed
                self.counts[name, key] += count
                self.tenths[name, key] += elapsed
            if _sample(group) != (n, duration):
                self.invalid = True
                return
            if "deadlines" in group and self.deadlines is not None:
                if not timing_deadlines.read(
                    self.deadlines, op, group["deadlines"], _sample(parts.get("ok"))
                ):
                    self.deadlines = None
            if "visibility_probes" in group and self.visibility is not None:
                probes = group["visibility_probes"]
                if timing_visibility.read(op, probes, _sample(parts.get("ok"))):
                    self.visibility.update(probes)
                else:
                    self.visibility = None
            total_n += n
            total_time += duration
        if _sample({"n": event.get("ops"), "ms": event.get("waited_ms")}) != (total_n, total_time):
            self.invalid = True


def wait_row(samples: Iterable[WaitOutcomes], *, complete: bool) -> dict[str, Any] | None:
    if not complete:
        return None
    counts: Counter[tuple[str, str]] = Counter()
    tenths: Counter[tuple[str, str]] = Counter()
    conditions: Counter[str] = Counter()
    condition_tenths: Counter[str] = Counter()
    deadlines: dict[str, timing_deadlines.Summary] | None = {}
    visibility: Counter[str] | None = Counter()
    for sample in samples:
        if sample.invalid:
            return None
        counts.update(sample.counts)
        tenths.update(sample.tenths)
        conditions.update(sample.conditions)
        condition_tenths.update(sample.condition_tenths)
        if sample.visibility is None:
            visibility = None
        elif visibility is not None:
            visibility.update(sample.visibility)
        if sample.deadlines is None:
            deadlines = None
        elif deadlines is not None:
            for op, row in sample.deadlines.items():
                timing_deadlines.merge(deadlines, op, **row)
    if not counts:
        return None
    by_op = {}
    for name in sorted({op for op, _ in counts}):
        by_op[name] = {
            key: {"n": counts[name, key], "ms": tenths[name, key] / 10} for key in _OUTCOMES
        }
    totals = {
        key: {
            "n": sum(counts[name, key] for name in by_op),
            "ms": sum(tenths[name, key] for name in by_op) / 10,
        }
        for key in _OUTCOMES
    }
    result: dict[str, Any] = {**totals, "by_op": by_op}
    if visibility:
        result["visibility_probes"] = timing_visibility.report(
            visibility, counts["expect_visible", "ok"]
        )
    if deadlines:
        result["deadlines"] = {
            op: {
                "near": row["near"],
                "measured": row["measured"],
                "unmeasured": counts[op, "ok"] - row["measured"],
                "timeout_ms": row["timeout_ms"],
                "remaining_ms": row["remaining_us"] / 1000,
                "confirmation_ms": (row["timeout_ms"] * 1000 - row["remaining_us"]) / 1000,
            }
            for op, row in sorted(deadlines.items())
        }
    if conditions:
        result["together_conditions"] = {
            key: {"n": conditions[key], "ms": condition_tenths[key] / 10} for key in _CONDITIONS
        }
    return result


def render_waits(row: dict[str, Any] | None, *, label: str = "engine operations") -> list[str]:
    if not row:
        return []
    parts = []
    for key in _OUTCOMES:
        bucket = row[key]
        if bucket["n"]:
            largest = max(
                row["by_op"],
                key=lambda op: (row["by_op"][op][key]["ms"], row["by_op"][op][key]["n"]),
            )
            cost = row["by_op"][largest][key]["ms"]
            parts.append(
                f"{key} {bucket['ms']:.1f} ms x{bucket['n']} (largest: {largest} {cost:.1f} ms)"
            )
    lines = [f"  {label}: " + ", ".join(parts)]
    if (v := row.get("visibility_probes")) and v["repeated"]:
        lines.append(
            f"    expect_visible repeated reads in {v['repeated']}/{v['measured']} measured successes, "
            f"{v['unmeasured']} unmeasured, {v['calls']} native calls, "
            f"{v['timeouts']} probe timeouts took {v['elapsed_ms']:.3f} ms "
            f"({v['requested_ms']} ms requested, included above)"
        )
    for op, margin in row.get("deadlines", {}).items():
        if margin["near"]:
            lines.append("    " + timing_deadlines.describe(op, margin))
    if split := row.get("together_conditions"):
        parts = [
            f"{k} {split[k]['ms']:.1f} ms x{split[k]['n']}" for k in _CONDITIONS if split[k]["n"]
        ]
        lines.append("    grouped checks within successful reads: " + ", ".join(parts))
    return lines
