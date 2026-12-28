"""Compare successful step positions in two saved runs. No live profiling or verdicts."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from heapq import heappush, heappushpop, nlargest
from operator import itemgetter
from typing import Any, NamedTuple

from ._repeated_steps import RepeatedSteps
from .assurance import strict_step_edge
from .profiling import OP_HINTS
from .timing_bindings import selection_mode, step_context

Event = dict[str, Any]
Position = tuple[str, str, str, str]
_position = itemgetter("project_id", "case_id", "variant_id", "step")
_revision = itemgetter("test", "plan_digest", "test_digest", "policy_digest")
_local = itemgetter("attempt_id", "proof_id", "worker")
_WORKER = re.compile(r"controller|gw[0-9]{1,9}")

# A failed run can still help locate a slow step. Timing_workload separately
# withholds the wall percentage. Do not tolerate damaged or ambiguous attempts.
_DIAGNOSTIC = {
    "nonpassing_test",
    "assurance_gap",
    "unsuccessful_run",
    "unknown_network_mock_origin",
    "non_strict_step",
}


class _Leaf(NamedTuple):
    key: Position
    revision: tuple[str, ...]
    local: tuple[str, ...]
    depth: int
    seq: int
    context: int | None


class _Sample(NamedTuple):
    signature: tuple[Any, ...]
    line: int
    worker: str
    seq: int
    ticks: int
    method: str | None
    previous: Position | None

    @property
    def label(self) -> tuple[Any, ...] | None:
        # Position matching already checked revision, depth and child count.
        # Across positions require an explicit target and keep method metadata.
        target = self.signature[4]
        return self.signature[3:] if target and target.strip() else None


def _identifiers(values: tuple[Any, ...]) -> bool:
    # Check every component before using a position or revision as a dict key.
    for value in values:
        if not isinstance(value, str) or not value.strip():
            return False
    return True


def _position_sample(
    start: Event,
    end: Event,
    ticks: int,
    revision: tuple[str, ...],
    local: tuple[str, ...],
    key: Position,
    previous: _Leaf | None,
    context: int | None,
) -> _Sample | None:
    if local != _local(end) or not _identifiers(local):
        return None
    worker = local[-1]
    seq, line, depth, children = end["seq"], start["source_line"], start["depth"], end["children"]
    if (
        not _WORKER.fullmatch(worker)
        or type(seq) is not int
        or not 0 < seq < 2**63
        or type(line) is not int
        or not 0 < line < 2**31
        or type(depth) is not int
        or type(end["depth"]) is not int
        or depth != end["depth"]
        or type(children) is not int
        or not strict_step_edge(start)
        or not strict_step_edge(end)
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
            or (producer is not None and not isinstance(producer, str))
            or (engine is not None and not isinstance(engine, str))
            or opening.get("producer") != producer
            or opening.get("engine_type") != engine
        ):
            return None
    mode = None
    if method == "select":
        mode = selection_mode(closing)
        if mode not in ("label", "value") or mode != selection_mode(opening):
            return None
    signature = (revision, depth, children, intent, target, method, producer, engine, mode, context)
    adjacent = None
    opening_seq = start.get("seq")
    if (
        previous is not None
        and children == 0
        and depth == previous.depth
        and type(opening_seq) is int
        and previous.seq + 1 == opening_seq < seq
        and local == previous.local
        and (context is None or previous.context is None or context == previous.context)
        and revision == previous.revision
        and key[:3] == previous.key[:3]
    ):
        adjacent = previous.key
    return _Sample(signature, line, worker, seq, ticks, method, adjacent)


class ComparedSteps(RepeatedSteps):
    """Reuse the profiler's validated pairs before its top-N cut, only for two runs."""

    def __init__(self, *, max_positions: int = 250_000) -> None:
        super().__init__()
        self.samples: dict[Position, _Sample | None] = {}
        self.max_positions = max_positions
        self.successful = 0
        self.problem: str | None = None
        self._revisions: dict[tuple[str, ...], tuple[str, ...]] = {}
        self._last: dict[str, _Leaf] = {}
        self._contexts: dict[tuple[str, ...], dict[str, int]] = {}

    def add(self, start: Event, end: Event, self_ms: float) -> None:
        super().add(start, end, self_ms)
        ok = end.get("status") == "ok"
        self.successful += int(ok)
        if self.problem:
            return
        # Reconciliation can interleave unrelated workers at every event.
        worker = start.get("worker")
        previous = self._last.pop(worker, None) if isinstance(worker, str) else None
        try:
            key = _position(start)
            same = key == _position(end)
        except KeyError:
            self.problem = "invalid_position"
            return
        if not same or not _identifiers(key):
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
            self._last.clear()
            self._contexts.clear()
            return
        self.samples[key] = None
        try:
            token = step_context(start.get("operation"), end.get("operation"))
        except ValueError:
            return
        try:
            local = _local(start)
            context = None
            if token is not None:
                # Include failed operations in the order, as in the workload digest.
                if local != _local(end) or not _identifiers(local):
                    return
                contexts = self._contexts.setdefault(local + key[:3], {})
                context = contexts.setdefault(token, len(contexts))
            if not ok:
                return
            revision = _revision(start)
            if revision != _revision(end) or not _identifiers(revision):
                return
            # Reuse the same revision tuple across all steps in a test.
            revision = self._revisions.setdefault(revision, revision)
            sample = _position_sample(
                start, end, round(self_ms * 10), revision, local, key, previous, context
            )
            self.samples[key] = sample
            if (
                sample is not None
                and end["children"] == 0
                and start["depth"] >= 0
                and type(start.get("seq")) is int
                and 0 < start["seq"] < sample.seq
            ):
                self._last[sample.worker] = _Leaf(
                    key, revision, local, start["depth"], sample.seq, context
                )
        except KeyError:
            # Older ledgers may lack individual identifiers or source lines.
            return


def _row(a: _Sample, b: _Sample) -> Event:
    return {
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


@dataclass(slots=True)
class _ClickGroup:
    sample: tuple[_Sample, _Sample, _Sample, _Sample]
    count: int = 0
    click_before: int = 0
    click_after: int = 0
    next_before: int = 0
    next_after: int = 0

    @property
    def weight(self) -> int:
        return max(self.click_before + self.next_before, self.click_after + self.next_after)

    def row(self) -> Event:
        x, y, a, b = self.sample
        before = self.click_before + self.next_before
        after = self.click_after + self.next_after
        return {
            "count": self.count,
            "next_method": a.method if a.method in OP_HINTS else None,
            "click_before_ms": self.click_before / 10,
            "click_after_ms": self.click_after / 10,
            "next_before_ms": self.next_before / 10,
            "next_after_ms": self.next_after / 10,
            "before_ms": before / 10,
            "after_ms": after / 10,
            "delta_ms": (after - before) / 10,
            "sample": {
                "before_worker": x.worker,
                "before_seq": [x.seq, a.seq],
                "after_worker": y.worker,
                "after_seq": [y.seq, b.seq],
            },
        }


class _ClickPairs:
    """Pool repeated adjacent labels without inferring the purpose of an untyped step."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.groups: dict[tuple[Any, ...], _ClickGroup] = {}
        self.omitted = 0

    def add(self, project: str, x: _Sample, y: _Sample, a: _Sample, b: _Sample) -> None:
        first, second = x.label, a.label
        if first is None or second is None:
            return
        key = (project, first, second)
        group = self.groups.get(key)
        if group is None:
            if len(self.groups) >= self.capacity:
                self.omitted += 1
                return
            group = self.groups[key] = _ClickGroup((x, y, a, b))
        group.count += 1
        group.click_before += x.ticks
        group.click_after += y.ticks
        group.next_before += a.ticks
        group.next_after += b.ticks

    def report(self, result: Event, limit: int) -> None:
        repeated = [g for g in self.groups.values() if g.count >= 2]
        if repeated or self.omitted:
            result["click_pairs"] = {
                "groups": len(repeated),
                "omitted_pairs": self.omitted,
                "rows": [g.row() for g in nlargest(limit, repeated, key=lambda g: g.weight)],
            }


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

    # Rank independently of the largest individual steps. The negative ordinal
    # breaks ties in ledger order without comparing labels or private IDs.
    limit = max(1, limit)
    offsets: list[tuple[int, int, _Sample, _Sample, _Sample, _Sample]] = []
    clicks = _ClickPairs(min(before.capacity, after.capacity))

    def candidates() -> Iterator[tuple[_Sample, _Sample]]:
        last: dict[str, tuple[Position, _Sample, _Sample]] = {}
        matched = adjacent = opposing = 0
        for key, a in before.samples.items():
            b = after.samples.get(key)
            if a is None or b is None or a.line != b.line or a.signature != b.signature:
                continue
            matched += 1
            prior = last.get(a.worker)
            if prior is not None and a.previous == b.previous == prior[0]:
                adjacent += 1
                _, x, y = prior
                if x.method == "click" and a.method != "click":
                    clicks.add(key[0], x, y, a, b)
                left, right = y.ticks - x.ticks, b.ticks - a.ticks
                if left * right < 0:
                    opposing += 1
                    entry = (min(abs(left), abs(right)), -matched, x, y, a, b)
                    if len(offsets) < limit:
                        heappush(offsets, entry)
                    else:
                        heappushpop(offsets, entry)
            last[a.worker] = (key, a, b)
            if a.ticks != b.ticks:
                yield a, b
        result.update(matched=matched, adjacent=adjacent, opposing=opposing)

    for a, b in nlargest(limit, candidates(), key=lambda pair: abs(pair[1].ticks - pair[0].ticks)):
        result["rows"].append(_row(a, b))
    result["offsets"] = [
        {
            "first": _row(x, y),
            "second": _row(a, b),
            "offset_ms": offset / 10,
            "delta_ms": (y.ticks - x.ticks + b.ticks - a.ticks) / 10,
        }
        for offset, _, x, y, a, b in sorted(offsets, reverse=True)
    ]
    clicks.report(result, limit)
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
    if report.get("offsets"):
        lines.append(
            f"Opposite changes in {report['opposing']}/{report['adjacent']} adjacent leaf pairs. "
            "Pairs can overlap. No causal inference."
        )
        for pair in report["offsets"][:top]:
            a, b = pair["first"], pair["second"]
            lines.append(
                f"  {pair['delta_ms']:+.1f} ms combined  "
                f"{a['method'] or 'step'} line {a['source_line']} {a['delta_ms']:+.1f} ms then "
                f"{b['method'] or 'step'} line {b['source_line']} {b['delta_ms']:+.1f} ms  "
                f"step.end {a['before_worker']} seq={a['before_seq']},{b['before_seq']} -> "
                f"{a['after_worker']} seq={a['after_seq']},{b['after_seq']}"
            )
    if clicks := report.get("click_pairs"):
        lines.append(
            f"Repeated click pairs ({clicks['groups']} groups, "
            f"{clicks['omitted_pairs']} pairs over capacity). Exclusive totals by label."
        )
        for row in clicks["rows"][:top]:
            sample = row["sample"]
            x, a_seq = sample["before_seq"]
            y, b_seq = sample["after_seq"]
            lines.append(
                f"  {row['count']}x click {row['click_before_ms']:.1f} -> "
                f"{row['click_after_ms']:.1f} ms then {row['next_method'] or 'step'} "
                f"{row['next_before_ms']:.1f} -> {row['next_after_ms']:.1f} ms  "
                f"combined {row['before_ms']:.1f} -> {row['after_ms']:.1f} ms "
                f"({row['delta_ms']:+.1f} ms)  sample step.end "
                f"{sample['before_worker']} seq={x},{a_seq} -> "
                f"{sample['after_worker']} seq={y},{b_seq}"
            )
    return lines
