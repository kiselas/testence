"""Compare successful step positions in two saved runs. No live profiling or verdicts."""

from __future__ import annotations

import re
from heapq import nlargest
from operator import itemgetter
from typing import Any, NamedTuple

from ._repeated_steps import RepeatedSteps
from .profiling import OP_HINTS
from .timing_bindings import selection_mode

Event = dict[str, Any]
Position = tuple[str, str, str, str]
_position = itemgetter("project_id", "case_id", "variant_id", "step")
_revision = itemgetter("test", "plan_digest", "test_digest", "policy_digest")
_local = itemgetter("attempt_id", "proof_id", "worker")

# A failed run can still help locate a slow step. Timing_workload separately
# withholds the wall percentage. Do not tolerate damaged or ambiguous attempts.
_DIAGNOSTIC = {
    "nonpassing_test",
    "assurance_gap",
    "unsuccessful_run",
    "unknown_network_mock_origin",
}


class _Sample(NamedTuple):
    signature: tuple[Any, ...]
    line: int
    worker: str
    seq: int
    ticks: int
    method: str | None


def _position_sample(
    start: Event, end: Event, ticks: int, revision: tuple[str, ...]
) -> _Sample | None:
    local = _local(start)
    if local != _local(end) or not all(isinstance(s, str) and s.strip() for s in local):
        return None
    worker = local[-1]
    seq, line, depth, children = end["seq"], start["source_line"], start["depth"], end["children"]
    if (
        not re.fullmatch(r"controller|gw[0-9]{1,9}", worker)
        or type(seq) is not int
        or not 0 < seq < 2**63
        or type(line) is not int
        or not 0 < line < 2**31
        or type(depth) is not int
        or type(end["depth"]) is not int
        or depth != end["depth"]
        or type(children) is not int
        or start.get("weakenings", []) != []
    ):
        return None
    intent, target = start["intent"], start.get("target")
    if (
        not isinstance(intent, str)
        or not intent.strip()
        or not isinstance(target, (str, type(None)))
    ):
        return None
    if len(intent) + len(target or "") > 1024:
        return None
    opening, closing = start.get("operation"), end.get("operation")
    method = producer = engine = None
    if opening is not None or closing is not None:
        if not isinstance(opening, dict) or not isinstance(closing, dict):
            return None
        method, producer, engine = (
            closing["method"],
            closing.get("producer"),
            closing.get("engine_type"),
        )
        if (
            not isinstance(method, str)
            or not method.strip()
            or opening["method"] != method
            or opening["dispatch"] != "not_called"
            or closing["dispatch"] != "returned"
            or any(v is not None and not isinstance(v, str) for v in (producer, engine))
            or opening.get("producer") != producer
            or opening.get("engine_type") != engine
        ):
            return None
    mode = None
    if method == "select":
        mode = selection_mode(closing)
        if mode not in ("label", "value") or mode != selection_mode(opening):
            return None
    signature = (revision, depth, children, intent, target, method, producer, engine, mode)
    return _Sample(signature, line, worker, seq, ticks, method)


class ComparedSteps(RepeatedSteps):
    """Reuse the profiler's validated pairs before its top-N cut, only for two runs."""

    def __init__(self, *, max_positions: int = 250_000) -> None:
        super().__init__()
        self.samples: dict[Position, _Sample | None] = {}
        self.max_positions = max_positions
        self.successful = 0
        self.problem: str | None = None
        self._revisions: dict[tuple[str, ...], tuple[str, ...]] = {}

    def add(self, start: Event, end: Event, self_ms: float) -> None:
        super().add(start, end, self_ms)
        ok = end.get("status") == "ok"
        self.successful += int(ok)
        if self.problem:
            return
        try:
            key = _position(start)
            same = key == _position(end)
        except KeyError:
            self.problem = "invalid_position"
            return
        if not same or not all(isinstance(s, str) and s.strip() for s in key):
            self.problem = "invalid_position"
            return
        if key in self.samples:
            # A failed second observation must also invalidate the first.
            self.samples[key] = None
            return
        if len(self.samples) >= self.max_positions:
            self.problem = "capacity"
            self.samples.clear()
            self._revisions.clear()
            return
        self.samples[key] = None
        if not ok:
            return
        try:
            revision = _revision(start)
            if revision != _revision(end) or not all(
                isinstance(s, str) and s.strip() for s in revision
            ):
                return
            # Reuse the same revision tuple across all steps in a test.
            self.samples[key] = _position_sample(
                start, end, round(self_ms * 10), self._revisions.setdefault(revision, revision)
            )
        except KeyError:
            # Older ledgers may lack individual identifiers or source lines.
            return


def changes(before: ComparedSteps, after: ComparedSteps, document: Event, limit: int) -> Event:
    result: Event = {
        "before_ok": before.successful,
        "after_ok": after.successful,
        "matched": 0,
        "rows": [],
    }
    for side, index in (("before", before), ("after", after)):
        if index.problem:
            return {**result, "withheld": index.problem}
        if (
            not document["profiles"][side]
            or document["profiles"][side]["unpaired_or_invalid"]
            or document["profiles"][side].get("id_collisions")
            or set(document["workload"][side]["issues"]) - _DIAGNOSTIC
        ):
            return {**result, "withheld": "incomplete_or_ambiguous"}

    def candidates():
        for key, a in before.samples.items():
            b = after.samples.get(key)
            if a is None or b is None or a.line != b.line or a.signature != b.signature:
                continue
            result["matched"] += 1
            if a.ticks != b.ticks:
                yield a, b

    for a, b in nlargest(
        max(1, limit), candidates(), key=lambda pair: abs(pair[1].ticks - pair[0].ticks)
    ):
        result["rows"].append(
            {
                "method": a.method if a.method in OP_HINTS else None,
                "source_line": a.line,
                "before_worker": a.worker,
                "before_seq": a.seq,
                "before_ms": a.ticks / 10,
                "after_worker": b.worker,
                "after_seq": b.seq,
                "after_ms": b.ticks / 10,
                "delta_ms": (b.ticks - a.ticks) / 10,
            }
        )
    return result


def render_changes(report: Event, top: int) -> list[str]:
    if report.get("withheld"):
        return [f"Step comparison withheld ({report['withheld']})."]
    lines = [
        f"Matched ok steps {report['matched']} (before {report['before_ok']}, "
        f"after {report['after_ok']}). Exclusive time, diagnostic only."
    ]
    for row in report["rows"][:top]:
        lines.append(
            f"  {row['delta_ms']:+.1f} ms  {row['method'] or 'step'} line {row['source_line']}  "
            f"{row['before_ms']:.1f} -> {row['after_ms']:.1f} ms  step.end "
            f"{row['before_worker']} seq={row['before_seq']} -> "
            f"{row['after_worker']} seq={row['after_seq']}"
        )
    return lines
