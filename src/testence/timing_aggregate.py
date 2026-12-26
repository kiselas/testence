"""Numeric-only diagnostics for long, parallel runs. No paths, labels or test IDs."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from .evidence import read_run_ledgers
from .evidence.reconcile import reconcile_events
from .profiling import PREPARATION
from .timing import PHASES
from .timing_attempts import AttemptTimes, attempt_row
from .timing_browser import BrowserReads, browser_row
from .timing_fixtures import fixture_report
from .timing_navigation import RouterProbes, probe_row
from .timing_polling import Polling, measured_ms, polling_row
from .timing_waits import OPERATIONS, WaitOutcomes, wait_row

_SCHEMA = "testence/timing-aggregate/1"
_LIFECYCLE = PREPARATION | {
    "driver.start",
    "browser.start",
    "browser.launch",
    "browser.worker_start",
    "browser.worker_close",
    "browser.worker_restart",
    "context.fresh",
    "browser.process_close",
    "context.close",
    "page.reuse",
    "recording",
    "driver.stop",
    "browser.close",
}


def _timestamp(value: Any) -> float | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.timestamp() if dt.tzinfo else None
    except (ValueError, OverflowError, OSError):
        return None


@dataclass
class _BrowserCloses:
    """Only time the leaf process close, never its parent or watchdog twice."""

    durations: list[float] = field(default_factory=list)
    worker_exit_ms: float = 0
    worker_exit_n: int = 0
    failed: int = 0
    deadline_exceeded: int = 0
    missing_duration: int = 0

    def observe(self, event: dict[str, Any], duration: float | None) -> None:
        if event["lifecycle_phase"] == "close.deadline_exceeded":
            self.deadline_exceeded += 1
            return
        if event.get("ok") is False:
            self.failed += 1
        if duration is None:
            self.missing_duration += 1
            return
        self.durations.append(duration)
        if event.get("nested_in") == "browser.worker_close":
            self.worker_exit_n += 1
            self.worker_exit_ms += duration

    def row(self) -> dict[str, Any]:
        values = self.durations
        return {
            "n": len(values),
            "ms": round(sum(values), 1) if values else None,
            "min_ms": min(values, default=None),
            "p50_ms": round(median(values), 1) if values else None,
            "max_ms": max(values, default=None),
            "worker_exit_n": self.worker_exit_n,
            "worker_exit_ms": round(self.worker_exit_ms, 1) if self.worker_exit_n else None,
            "failed": self.failed,
            "deadline_exceeded": self.deadline_exceeded,
            "missing_duration": self.missing_duration,
        }


def _distribution(values: list[float]) -> dict[str, Any]:
    n = len(values)
    if not n:
        return {"n": 0, "ms": None, "p50_ms": None, "p95_ms": None}
    # Keep execution order for the deciles. Share one sort for both percentiles.
    ordered = sorted(values)
    midpoint = n // 2
    p50 = ordered[midpoint] if n % 2 else (ordered[midpoint - 1] + ordered[midpoint]) / 2
    return {
        "n": n,
        "ms": round(sum(values), 1),
        "p50_ms": round(p50, 1),
        "p95_ms": ordered[math.ceil(n * 0.95) - 1],
    }


@dataclass
class _AttemptOrder:
    """Keep local order. A missing first sample must never promote a later test."""

    active: tuple[str | None, ...] | None = None
    current: dict[str, float] = field(default_factory=dict)
    first: dict[str, float] | None = None
    later: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    invalid: bool = False

    def observe(self, event: dict[str, Any], duration: float | None = None) -> None:
        if self.invalid:
            return
        identity = (
            event.get("test"),
            event.get("nodeid"),
            event.get("project_id"),
            event.get("run_id"),
            event.get("run"),
            event.get("case_id"),
            event.get("variant_id"),
            event.get("attempt_id"),
            event.get("proof_id"),
        )
        if event["kind"] == "test.start":
            if (
                self.active is not None
                or not (identity[0] or identity[1])
                or any(v is not None and not isinstance(v, str) for v in identity)
            ):
                self.invalid = True
            self.active = identity
            self.current = {}
        elif self.active != identity or duration is None:
            self.invalid = True
        elif event["kind"] == "test.phase":
            phase = event.get("phase")
            if phase not in PHASES or phase in self.current:
                self.invalid = True
            else:
                self.current[phase] = duration
        else:
            # Three phase samples and one endpoint, each rounded to 0.1 ms.
            if sum(self.current.values()) - duration > 0.2 + 1e-9:
                self.invalid = True
                return
            if self.first is None:
                self.first = self.current
            else:
                for phase, ms in self.current.items():
                    self.later[phase].append(ms)
            self.active = None

    def row(self, durations: list[float]) -> dict[str, Any] | None:
        if self.invalid or self.active is not None or self.first is None or not durations:
            return None
        return {
            "first": {
                **_distribution(durations[:1]),
                "phases": {
                    p: _distribution([self.first[p]] if p in self.first else []) for p in PHASES
                },
            },
            "later": {
                **_distribution(durations[1:]),
                "phases": {p: _distribution(self.later[p]) for p in PHASES},
            },
        }


@dataclass
class _Worker:
    times: AttemptTimes = field(default_factory=AttemptTimes)
    order: _AttemptOrder = field(default_factory=_AttemptOrder)
    durations: list[float] = field(default_factory=list)
    phases: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    phase_samples: Counter[str] = field(default_factory=Counter)
    last_ts: str | None = None
    started: int = 0
    ended: int = 0
    retries: int = 0
    retry_ms: float = 0

    def row(self, index: int, finish: float | None, last: float | None) -> dict[str, Any]:
        distribution = _distribution(self.durations)
        n = len(self.durations)
        window = math.ceil(n / 10)
        return {
            "index": index,
            "attempts": self.started,
            "completed": self.ended,
            "measured": n,
            "repeated_attempts": self.retries,
            "repeated_ms": round(self.retry_ms, 1),
            "attempt_ms": distribution["ms"] if n else 0,
            "phases_ms": {p: round(self.phases[p], 1) for p in PHASES},
            "phase_samples": {p: self.phase_samples[p] for p in PHASES},
            "p50_ms": distribution["p50_ms"],
            "p95_ms": distribution["p95_ms"],
            "first_decile_p50_ms": round(median(self.durations[:window]), 1) if n >= 10 else None,
            "last_decile_p50_ms": round(median(self.durations[-window:]), 1) if n >= 10 else None,
            "finished_before_last_ms": round(1000 * (last - finish), 1)
            if last is not None and finish is not None
            else None,
        }


def aggregate(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Take raw, time-ordered shard events. Distinguish overlapping measurements."""
    workers: dict[str, _Worker] = defaultdict(_Worker)
    closes: dict[str, _BrowserCloses] = defaultdict(_BrowserCloses)
    all_closes = _BrowserCloses()
    polls: dict[str, Polling] = defaultdict(Polling)
    browser: dict[str, BrowserReads] = defaultdict(BrowserReads)
    probes: dict[str, RouterProbes] = defaultdict(RouterProbes)
    waits = WaitOutcomes()
    starts: Counter[str] = Counter()
    ends: Counter[str] = Counter()
    fixtures: dict[str, Any] = {}
    issues: Counter[str] = Counter()
    groups: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    wall = None
    for event in events:
        kind = event.get("kind")
        if kind not in ("run.start", "run.end"):
            continue
        worker = str(event.get("worker") or "controller")
        if kind == "run.start":
            starts[worker] += 1
            if worker != "controller":
                workers[worker]
        else:
            ends[worker] += 1
            fixtures[worker] = event.get("fixture_timing")
            if worker == "controller":
                wall = measured_ms(event.get("duration_ms"))
    for event in reconcile_events(events):
        worker = str(event.get("worker") or "controller")
        kind = event.get("kind")
        if kind in ("ledger.damage", "worker.crash"):
            issues[kind] += 1
        elif kind == "test.start":
            polls[worker].first = None
            w = workers[worker]
            w.started += 1
            if event.get("synthetic"):
                w.order.invalid = True
            else:
                w.order.observe(event)
                w.times.observe(event)
        elif kind == "test.end":
            polls[worker].first = None
            if event.get("synthetic"):
                issues["missing_attempts"] += 1
                continue
            w = workers[worker]
            w.ended += 1
            w.last_ts = event.get("ts")
            duration = measured_ms(event.get("duration_ms"))
            w.order.observe(event, duration)
            w.times.observe(event)
            if duration is None:
                issues["missing_duration"] += 1
                continue
            w.durations.append(duration)
            if event.get("rerun"):
                w.retries += 1
                w.retry_ms += duration
        elif kind == "test.phase":
            phase = event.get("phase")
            duration = measured_ms(event.get("duration_ms"))
            w = workers[worker]
            if event.get("synthetic"):
                w.order.invalid = True
            else:
                w.order.observe(event, duration)
            if phase in PHASES and duration is not None:
                w.phases[phase] += duration
                w.phase_samples[phase] += 1
            else:
                issues["invalid_phase"] += 1
        elif kind == "net":
            browser[worker].observe(event)
        elif kind == "test.waits":
            probes[worker].observe(event)
            waits.observe(event)
            if not isinstance(event.get("by_op"), dict):
                continue
            for op, values in event["by_op"].items():
                if not isinstance(values, dict):
                    continue
                duration = measured_ms(values.get("ms"))
                n = values.get("n")
                if duration is not None and type(n) is int and n > 0:
                    key = op if op in OPERATIONS else "other"
                    groups["operations"][key] += duration
                    counts["operations"][key] += n
        elif kind == "oracle" and "observation" in event:
            polls[worker].observe(event["observation"])
        elif kind == "api.request" or (kind == "note" and event.get("lifecycle_phase")):
            if kind == "api.request":
                polls[worker].request(event)
            duration = measured_ms(event.get("duration_ms"))
            phase = event.get("lifecycle_phase")
            if kind == "note" and (
                phase == "browser.process_close"
                or (
                    phase == "close.deadline_exceeded"
                    and event.get("step") == "browser.process_close"
                )
            ):
                closes[worker].observe(event, duration)
                all_closes.observe(event, duration)
            if duration is None:
                continue
            group = "api" if kind == "api.request" else "lifecycle"
            key = (
                "request"
                if group == "api"
                else phase
                if isinstance(phase, str) and phase in _LIFECYCLE
                else "other"
            )
            groups[group][key] += duration
            counts[group][key] += 1
    if not workers:
        issues["no_workers"] += 1
    for worker in {"controller", *workers, *starts, *ends}:
        if starts[worker] != 1 or ends[worker] != 1:
            issues["incomplete_shards"] += 1
    if not wall or ends["controller"] != 1:
        issues["missing_controller_duration"] += 1
        wall = None
    for w in workers.values():
        if w.started != w.ended:
            issues["unpaired_workers"] += 1
        if wall and sum(w.durations) > wall + max(1, w.ended * 0.05):
            issues["inconsistent_duration"] += 1
        if sum(w.phases.values()) > sum(w.durations) + max(1, w.ended * 0.2):
            issues["inconsistent_phases"] += 1
    # Only the final real end on each worker participates in the comparison.
    # A missing final timestamp must not fall back to an earlier one.
    finishes = {
        k: _timestamp(w.last_ts) if w.ended and not issues else None for k, w in workers.items()
    }
    last = max((ts for ts in finishes.values() if ts is not None), default=None)
    if any(w.ended and finishes[k] is None for k, w in workers.items()):
        last = None
    rows = [w.row(i, finishes[k], last) for i, (k, w) in enumerate(workers.items(), 1)]
    for name, row in zip(workers, rows, strict=True):
        w = workers[name]
        row["attempt_order"] = None if issues else w.order.row(w.durations)
        row["attempt_timing"] = attempt_row([w.times], complete=not issues)
        row["fixture_timing"] = fixture_report([fixtures.get(name)], complete=not issues)
        row["polling"] = polling_row([polls[name]], complete=not issues)
        row["browser_reads"] = browser_row([browser[name]], complete=not issues)
        row["router_probes"] = probe_row([probes[name]], complete=not issues)
        if name in closes:
            row["browser_close"] = closes[name].row()
    total = sum(row["attempt_ms"] for row in rows)
    capacity = wall * len(rows) if wall and not issues else None
    phase_total = sum(sum(w.phases.values()) for w in workers.values())
    # Equal counts alone hide a duplicate on one attempt and a gap on another.
    attempt_timing = attempt_row((w.times for w in workers.values()), complete=not issues)
    full_phases = attempt_timing is not None and all(
        not w.order.invalid
        and w.order.active is None
        and all(w.phase_samples[p] == w.ended for p in PHASES)
        for w in workers.values()
    )

    def breakdown(group: str) -> list[dict[str, Any]]:
        result = [
            {"name": key, "ms": round(ms, 1), "n": counts[group][key]}
            for key, ms in groups[group].items()
        ]
        return sorted(result, key=lambda r: -r["ms"])

    return {
        "schema": _SCHEMA,
        "wall_ms": wall,
        "issues": dict(issues),
        "workers": rows,
        "attempts": sum(w.started for w in workers.values()),
        "attempt_ms": round(total, 1),
        "attempt_timing": attempt_timing,
        "fixture_timing": fixture_report(fixtures.values(), complete=not issues),
        "phases_ms": {p: round(sum(w.phases[p] for w in workers.values()), 1) for p in PHASES},
        "outside_attempt_ms": round(max(0, capacity - total), 1) if capacity else None,
        "attempt_overhead_ms": round(max(0, total - phase_total), 1)
        if capacity and full_phases and total
        else None,
        "longest_minus_mean_ms": round(max(r["attempt_ms"] for r in rows) - total / len(rows), 1)
        if capacity
        else None,
        "operations": breakdown("operations"),
        "wait_outcomes": wait_row([waits], complete=not issues),
        "router_probes": probe_row(probes.values(), complete=not issues),
        "api": breakdown("api"),
        "polling": polling_row(list(polls.values()), complete=not issues),
        "browser_reads": browser_row(browser.values(), complete=not issues),
        "lifecycle": breakdown("lifecycle"),
        "browser_close": all_closes.row(),
    }


def load_aggregate(path: Path) -> dict[str, Any]:
    if not path.is_dir():
        raise ValueError("timing input must be a run directory")
    return aggregate(read_run_ledgers(path))
