"""Separate successful engine calls from raised errors without guessing from test status."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import timing_deadlines, timing_rows, timing_state, timing_visibility
from .profiling import OP_HINTS
from .timing_polling import measured_ms

# Neither the aggregate report nor a timing breakdown should reveal custom labels.
OPERATIONS = frozenset(OP_HINTS) | {
    "click",
    "fill",
    "goto",
    "navigate(spa)",
    "open(unmounted)",
    "reload",
    "type",
    "check",
    "uncheck",
    "select",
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
        op = entry["op"]
        group = by_op.get(op)
        if group is None:
            group = by_op[op] = {"n": 0, "ms": 0.0, "outcomes": {}}
        ok = entry.get("ok")
        outcome = "ok" if ok is True else "failed" if ok is False else "unknown"
        parts = group["outcomes"]
        part = parts.get(outcome)
        if part is None:
            part = parts[outcome] = {"n": 0, "ms": 0.0}
        if (key := timing_visibility.OP_PROBES.get(op)) and key in entry:
            if probes := timing_visibility.sample(entry, key=key):
                timing_visibility.add(group, probes, key=key)
        if ("state_probes" in entry or "field_probes" in entry) and (
            state := timing_state.sample(entry)
        ):
            timing_state.add(group, state, field="field_probes" in entry)
        if "confirmation" in entry and (sample := timing_deadlines.confirmation(entry)):
            limit, left = sample
            timing_deadlines.merge(group, "deadlines", limit, left, 1, int(left <= limit * 100))
        if op in _GROUPED and ok is True:
            if "row_samples" in entry and (readings := timing_rows.sample(entry)):
                timing_rows.add(group, readings)
                if "row_cost" in entry and (cost := timing_rows.cost(entry, readings)):
                    timing_rows.add_cost(group, readings[0], cost)
            condition = entry.get("condition")
            if condition not in _CONDITIONS:
                condition = "unknown"
            bucket = group.setdefault("conditions", {}).setdefault(condition, {"n": 0, "ms": 0.0})
            bucket["ms"] = round(bucket["ms"] + entry["ms"], 1)
            bucket["n"] += 1
        # Until the first different outcome both sums have the same history.
        # Keep distinct rows so a later failure can diverge without a rescan.
        group["ms"] = round(group["ms"] + entry["ms"], 1)
        group["n"] += 1
        if len(parts) == 1:
            part["ms"] = group["ms"]
            part["n"] = group["n"]
        else:
            part["ms"] = round(part["ms"] + entry["ms"], 1)
            part["n"] += 1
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


_DETAIL_KEYS = frozenset(timing_visibility.PROBE_OPS) | {
    "state_probes",
    "field_probes",
    "row_samples",
    "row_cost",
}


@dataclass(slots=True)
class _Details:
    """Optional diagnostics. None on a counter denotes persistent damage."""

    conditions: Counter[str] = field(default_factory=Counter)
    condition_tenths: Counter[str] = field(default_factory=Counter)
    probes: dict[str, Counter[str] | None] = field(default_factory=dict)
    states: dict[str, Counter[str]] | None = field(default_factory=dict)
    rows: Counter[str] | None = field(default_factory=Counter)
    row_cost: Counter[str] | None = field(default_factory=Counter)

    def _merge_probes(self, key: str, values: dict[str, int] | None) -> None:
        # Allocate only for observed metrics. Damage to one family is sticky
        # across workers and never discards another family's measurements.
        if values is None:
            self.probes[key] = None
        elif key not in self.probes:
            self.probes[key] = Counter(values)
        elif (totals := self.probes[key]) is not None:
            totals.update(values)

    def read_conditions(self, group: dict[str, Any], ok: Any) -> bool:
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

    def read(self, op: str, group: dict[str, Any], successful: tuple[int, int] | None) -> None:
        if "visibility_probes" in group or "hidden_probes" in group or "text_probes" in group:
            # Check even misplaced keys. Otherwise a damaged aggregate
            # could leave partial totals for a different operation.
            for key in timing_visibility.PROBE_OPS:
                if key in group:
                    probes = group[key]
                    valid = timing_visibility.read(op, probes, successful, key=key)
                    self._merge_probes(key, probes if valid else None)
        if self.states is not None and ("state_probes" in group or "field_probes" in group):
            if not timing_state.read(self.states, op, group, successful):
                self.states = None
        if "row_samples" in group and self.rows is not None:
            if timing_rows.read(op, group):
                self.rows.update(group["row_samples"])
            else:
                self.rows = None
        if "row_cost" in group and self.row_cost is not None:
            if (
                self.rows is not None
                and "row_samples" in group
                and timing_rows.read_cost(group, successful)
            ):
                self.row_cost.update(group["row_cost"])
            else:
                self.row_cost = None

    def merge(self, sample: _Details) -> None:
        if sample.conditions:
            self.conditions.update(sample.conditions)
            self.condition_tenths.update(sample.condition_tenths)
        for key, probes in sample.probes.items():
            self._merge_probes(key, probes)
        if sample.states is None:
            self.states = None
        elif self.states is not None and sample.states:
            for op, state in sample.states.items():
                if op not in self.states:
                    self.states[op] = Counter()
                self.states[op].update(state)
        if sample.rows is None:
            self.rows = None
        elif self.rows is not None and sample.rows:
            self.rows.update(sample.rows)
        if sample.row_cost is None:
            self.row_cost = None
        elif self.row_cost is not None and sample.row_cost:
            self.row_cost.update(sample.row_cost)


class WaitOutcomes:
    """Only publish a partition when both counts and durations reconcile."""

    def __init__(self) -> None:
        self.counts: Counter[tuple[str, str]] = Counter()
        self.tenths: Counter[tuple[str, str]] = Counter()
        self.deadlines: dict[str, timing_deadlines.Summary] | None = {}
        self.details: _Details | None = None
        self.invalid = False

    def _details(self) -> _Details:
        if self.details is None:
            self.details = _Details()
        return self.details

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
            parts = group["outcomes"] if "outcomes" in group else {"unknown": group}
            if not isinstance(parts, dict) or not parts:
                self.invalid = True
                return
            name = op if op in OPERATIONS else "other"
            if op in _GROUPED and not self._details().read_conditions(group, parts.get("ok")):
                self.invalid = True
                return
            if len(parts) == 1 and "ok" in parts:
                # Most groups have exactly one successful partition.
                part = parts["ok"]
                successful = _sample(part)
                if successful is None:
                    self.invalid = True
                    return
                n, duration = successful
                index = (name, "ok")
                self.counts[index] = self.counts.get(index, 0) + n
                self.tenths[index] = self.tenths.get(index, 0) + duration
            else:
                n = duration = 0
                successful = None
                for key, part in parts.items():
                    sample = _sample(part)
                    if key not in _OUTCOMES or sample is None:
                        self.invalid = True
                        return
                    count, elapsed = sample
                    if key == "ok":
                        successful = sample
                    n += count
                    duration += elapsed
                    index = (name, key)
                    self.counts[index] = self.counts.get(index, 0) + count
                    self.tenths[index] = self.tenths.get(index, 0) + elapsed
            # One outcome usually repeats the exact validated count and time.
            # Reject bool/float aliases for counts and bool aliases for times.
            # Mixed outcomes still reconcile in integer tenths.
            same = len(parts) == 1 and (
                group is part
                or (
                    type(group.get("n")) is int
                    and group["n"] == n
                    and type(group.get("ms")) in (float, int)
                    and group["ms"] == part["ms"]
                )
            )
            if not same and _sample(group) != (n, duration):
                self.invalid = True
                return
            if "deadlines" in group and self.deadlines is not None:
                if not timing_deadlines.read(self.deadlines, op, group["deadlines"], successful):
                    self.deadlines = None
            if not _DETAIL_KEYS.isdisjoint(group):
                self._details().read(op, group, successful)
            total_n += n
            total_time += duration
        if _sample({"n": event.get("ops"), "ms": event.get("waited_ms")}) != (total_n, total_time):
            self.invalid = True


def wait_row(samples: Iterable[WaitOutcomes], *, complete: bool) -> dict[str, Any] | None:
    if not complete:
        return None
    # Per-test and aggregate reports pass one already validated accumulator.
    # A generator can mutate its current item before yielding the next one,
    # so merge those eagerly without a lookahead.
    if (type(samples) is list or type(samples) is tuple) and len(samples) == 1:
        sample = samples[0]
        return None if sample.invalid else _report(sample)
    merged = WaitOutcomes()
    for sample in samples:
        if sample.invalid:
            return None
        merged.counts.update(sample.counts)
        merged.tenths.update(sample.tenths)
        if sample.details is not None:
            merged._details().merge(sample.details)
        if sample.deadlines is None:
            merged.deadlines = None
        elif merged.deadlines is not None:
            for op, row in sample.deadlines.items():
                timing_deadlines.merge(merged.deadlines, op, **row)
    return _report(merged)


def _report(sample: WaitOutcomes) -> dict[str, Any] | None:
    """Project fresh output without updating any input counters."""
    counts, tenths = sample.counts, sample.tenths
    details, deadlines = sample.details, sample.deadlines
    if not counts:
        return None
    by_op = {}
    calls = dict.fromkeys(_OUTCOMES, 0)
    elapsed = dict.fromkeys(_OUTCOMES, 0)
    for name in sorted({op for op, _ in counts}):
        buckets = {}
        for key in _OUTCOMES:
            index = name, key
            n = counts.get(index, 0)
            duration = tenths.get(index, 0)
            buckets[key] = {"n": n, "ms": duration / 10}
            calls[key] += n
            elapsed[key] += duration
        by_op[name] = buckets
    totals = {key: {"n": calls[key], "ms": elapsed[key] / 10} for key in _OUTCOMES}
    result: dict[str, Any] = {**totals, "by_op": by_op}
    if details and details.probes:
        for metric, operation in timing_visibility.PROBE_OPS.items():
            if totals_probes := details.probes.get(metric):
                result[metric] = timing_visibility.report(totals_probes, counts[operation, "ok"])
    if details and details.states:
        result["state_probes"] = {
            op: timing_state.report(state, counts[op, "ok"])
            for op, state in sorted(details.states.items())
        }
    if details and details.rows:
        result["row_samples"] = timing_rows.report(details.rows, counts["observe_together", "ok"])
        if details.row_cost:
            result["row_cost"] = timing_rows.cost_report(
                details.row_cost, counts["observe_together", "ok"]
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
    if details and details.conditions:
        result["together_conditions"] = {
            key: {"n": details.conditions[key], "ms": details.condition_tenths[key] / 10}
            for key in _CONDITIONS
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
    for metric, operation in timing_visibility.PROBE_OPS.items():
        v = row.get(metric)
        if not v or not v["repeated"]:
            continue
        lines.append(
            f"    {operation} repeated reads in {v['repeated']}/{v['measured']} measured successes, "
            f"{v['unmeasured']} unmeasured, {v['calls']} native calls, "
            f"{v['timeouts']} probe timeouts took {v['elapsed_ms']:.3f} ms "
            f"({v['requested_ms']} ms requested, included above)"
        )
    for op, state in row.get("state_probes", {}).items():
        if state["repeated"]:
            lines.append(
                f"    {op} repeated reads in {state['repeated']}/{state['measured']} measured successes, "
                f"{state['unmeasured']} unmeasured, {state['mismatches']} mismatches, "
                f"{state['timeouts']} probe timeouts, {state['native']} native expectations, "
                f"{state['pauses']} pauses took {state['pause_ms']:.3f} ms (included above)"
            )
    for op, margin in row.get("deadlines", {}).items():
        if margin["near"]:
            lines.append("    " + timing_deadlines.describe(op, margin))
    if split := row.get("together_conditions"):
        parts = [
            f"{k} {split[k]['ms']:.1f} ms x{split[k]['n']}" for k in _CONDITIONS if split[k]["n"]
        ]
        lines.append("    grouped checks within successful reads: " + ", ".join(parts))
    if rows := row.get("row_samples"):
        if cost := row.get("row_cost"):
            lines.append(
                f"    observe_together cost across {cost['measured']} calls "
                f"({cost['unmeasured']} unmeasured): {cost['reads']} reads "
                f"in {cost['read_ms']:.3f} ms ({cost['timeouts']} timeouts, {cost['late']} late), "
                f"{cost['pauses']} pauses in {cost['pause_ms']:.3f} ms"
            )
        lines.append(
            f"    observe_together sampled {rows['samples']} times across {rows['measured']} "
            f"calls ({rows['unmeasured']} unmeasured), {rows['changes']} changes, "
            f"{rows['unchanged']} identical repeats"
        )
        if rows["split"]:
            lines.append(
                "    Groups where all fields matched separately but never together "
                f"in the samples = {rows['split']}"
            )
    return lines
