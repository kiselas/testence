"""Bounded offline ranking of failed simultaneous UI checks, never a verdict."""

from __future__ import annotations

import re
from bisect import insort_right
from collections.abc import Collection
from typing import Any

from .assurance import UI_READ_METHODS, attempt_scope, ui_steps
from .timing_polling import measured_ms


def _group(event: dict[str, Any]) -> bool:
    op = event.get("operation")
    return isinstance(op, dict) and op.get("method") == "expect_together"


def _reason(events: list[dict[str, Any]], end: dict[str, Any]) -> str | None:
    # Validate just this leaf against the attempt's declarations. Never parse
    # a free-form exception or distribute the attempt's aggregate wait time.
    opening = events[1]
    if not opening.get("test") or attempt_scope(events[0]) != attempt_scope(opening):
        return None
    checks = events[2:]
    if not 2 <= len(checks) <= 8 or len(ui_steps([*events, end])) != len(checks):
        return None
    if end["operation"]["dispatch"] == "raised":
        return "unavailable"
    if any(c["actual"].get("error") == "ambiguous" for c in checks):
        return "ambiguous"
    return "mismatch"


def failed_groups(
    events: list[dict[str, Any]], limit: int, candidates: int, workers: Collection[str]
) -> dict[str, Any] | None:
    """Only invoked for complete profiles containing failed expect_together ends."""
    starts: dict[str, dict[str, Any]] = {}
    pending: dict[str, list[dict[str, Any]]] = {}
    sequences: dict[str, int] = {}
    totals = {key: [0, 0] for key in ("mismatch", "ambiguous", "unavailable")}
    rows: list[dict[str, Any]] = []
    for event in events:
        kind = event.get("kind")
        if kind not in (
            "step.start",
            "step.end",
            "assertion",
            "api.request",
            "test.start",
            "test.end",
        ):
            continue
        worker = event.get("worker", "controller")
        if not isinstance(worker, str) or worker not in workers:
            return None
        if kind == "test.start":
            if worker in starts:
                return None
            starts[worker] = event
        elif kind == "test.end":
            pending.pop(worker, None)
            anchor = starts.pop(worker, None)
            if anchor is None or attempt_scope(anchor) != attempt_scope(event):
                return None
        elif kind == "step.start":
            # Any nested step precludes attribution to its parent.
            pending.pop(worker, None)
            if worker in starts and _group(event):
                pending[worker] = [starts[worker], event]
        elif kind == "assertion":
            if (leaf := pending.get(worker)) is not None:
                if len(leaf) < 10:
                    leaf.append(event)
                else:
                    pending.pop(worker)
        elif kind == "api.request":
            if event.get("method") not in UI_READ_METHODS:
                pending.pop(worker, None)
        else:
            seq = event.get("seq")
            if type(seq) is not int or not sequences.get(worker, 0) < seq < 2**63:
                return None
            sequences[worker] = seq
            leaf = pending.pop(worker, None)
            if not leaf or event.get("status") != "fail" or not _group(event):
                continue
            step = event.get("step")
            ms = measured_ms(event.get("duration_ms"))
            if (
                ms is None
                or not isinstance(step, str)
                or not re.fullmatch(r"s[0-9]{1,9}", step)
                or not re.fullmatch(r"controller|gw[0-9]{1,9}", worker)
                or not (reason := _reason(leaf, event))
            ):
                continue
            # A validated expect_together has zero children. Its duration
            # already includes every field, wait and failure diagnostic.
            ticks = round(round(ms, 1) * 10)
            totals[reason][0] += 1
            totals[reason][1] += ticks
            if len(rows) == limit and rows[-1]["self_ms"] >= ticks / 10:
                continue
            insort_right(
                rows,
                dict(
                    worker=worker,
                    seq=seq,
                    step=step,
                    self_ms=ticks / 10,
                    reason=reason,
                    fields=len(leaf) - 2,
                ),
                key=lambda r: -r["self_ms"],
            )
            if len(rows) > limit:
                rows.pop()
    if starts:
        return None
    count = sum(n for n, _ in totals.values())
    return {
        "n": count,
        "omitted": candidates - count,
        "self_ms": sum(ticks for _, ticks in totals.values()) / 10,
        "by_reason": {k: {"n": n, "self_ms": ticks / 10} for k, (n, ticks) in totals.items()},
        "rows": rows,
    }


def render_groups(run: dict[str, Any], top: int, prefix: str = "") -> list[str]:
    if "failed_groups" not in run:
        return []
    report = run["failed_groups"]
    label = f"  {prefix}failed expect_together"
    if report is None:
        return [f"{label} timing unavailable due to incomplete steps or ledger"]
    lines = [
        f"{label} x{report['n']}  {report['self_ms']:.1f} ms self "
        f"({report['omitted']} omitted, overlaps phase and wait times)"
    ]
    if report["n"] > min(top, len(report["rows"])):
        lines.append(
            "    "
            + ", ".join(
                f"{reason} x{bucket['n']}  {bucket['self_ms']:.1f} ms"
                for reason, bucket in report["by_reason"].items()
                if bucket["n"]
            )
        )
    for row in report["rows"][:top]:
        lines.append(
            f"    {row['self_ms']:.1f} ms  {row['reason']}  {row['fields']} fields  "
            f"{row['step']}  step.end {row['worker']} seq={row['seq']}"
        )
    return lines
