"""Completed attempts and directly measured failure pack costs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .timing_polling import measured_ms

_STATUSES = ("saved", "failed", "not_requested", "no_engine", "missing", "invalid")


@dataclass
class AttemptTimes:
    """Pair only within a worker. Do not recover capture time from a settle or a gap."""

    active: dict[str, tuple[Any, ...]] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)
    invalid: bool = False
    completed: int = 0
    elapsed: float = 0
    capture_ms: float = 0
    counts: Counter[str] = field(default_factory=Counter)

    def observe(self, event: dict[str, Any], *, per_test: AttemptTimes | None = None) -> None:
        """Decode once, pairing independently in the run and the optional test."""
        scopes = (self,) if per_test is None or per_test is self else (self, per_test)
        worker = str(event.get("worker") or "controller")
        test = event.get("nodeid") or event.get("test")
        proof = event.get("proof_id")
        identity = (
            test,
            event.get("project_id"),
            event.get("run_id"),
            event.get("case_id"),
            event.get("variant_id"),
            event.get("attempt_id"),
            proof,
        )
        if not test or event.get("synthetic"):
            for scope in scopes:
                scope.invalid = True
        if event["kind"] == "test.start":
            for scope in scopes:
                if worker in scope.active:
                    scope.invalid = True
                if isinstance(proof, str) and proof:
                    if proof in scope.seen:
                        scope.invalid = True
                    scope.seen.add(proof)
                scope.active[worker] = identity
            return
        duration = measured_ms(event.get("duration_ms"))
        capture = None
        for scope in scopes:
            if scope.active.pop(worker, None) != identity or duration is None:
                scope.invalid = True
                continue
            if capture is None:
                capture = _capture(event, duration)
            status, ms = capture
            scope.completed += 1
            scope.elapsed += duration
            scope.capture_ms += ms
            scope.counts[status] += 1

    def row(self, *, complete: bool) -> dict[str, Any] | None:
        if not complete or self.invalid or self.active or not self.completed:
            return None
        return _report(self.completed, self.elapsed, self.capture_ms, self.counts)


def _capture(event: dict[str, Any], duration: float) -> tuple[str, float]:
    if "failure_capture" not in event:
        return "missing", 0.0
    capture = event["failure_capture"]
    if not isinstance(capture, dict):
        return "invalid", 0.0
    status = capture.get("status")
    if not isinstance(status, str) or bool(event.get("pack")) != (status == "saved"):
        return "invalid", 0.0
    if status in ("no_engine", "not_requested"):
        return ("invalid" if "duration_ms" in capture else status), 0.0
    ms = measured_ms(capture.get("duration_ms"))
    if status not in ("saved", "failed") or ms is None or ms > duration:
        return "invalid", 0.0
    return status, ms


def attempt_row(groups: Iterable[AttemptTimes], *, complete: bool) -> dict[str, Any] | None:
    if not complete:
        return None
    completed = 0
    elapsed = capture_ms = 0.0
    counts: Counter[str] = Counter()
    seen: set[str] = set()
    for group in groups:
        if group.invalid or group.active or not seen.isdisjoint(group.seen):
            return None
        seen.update(group.seen)
        completed += group.completed
        elapsed += group.elapsed
        capture_ms += group.capture_ms
        counts.update(group.counts)
    if not completed:
        return None
    return _report(completed, elapsed, capture_ms, counts)


def _report(
    completed: int, elapsed: float, capture_ms: float, counts: Counter[str]
) -> dict[str, Any]:
    return {
        "completed": completed,
        "ms": round(elapsed, 1),
        "failure_capture": {
            **{s: counts[s] for s in _STATUSES},
            "ms": None if counts["invalid"] or counts["missing"] else round(capture_ms, 1),
        },
    }


def render_attempts(row: dict[str, Any] | None) -> str:
    if row is None:
        return "attempt time unavailable"
    capture = row["failure_capture"]
    ms = capture["ms"]
    time = "unavailable" if ms is None else f"{ms:.1f} ms"
    noun = "attempt" if row["completed"] == 1 else "attempts"
    return (
        f"{row['completed']} {noun}, {row['ms'] / 1000:.1f} s summed, "
        f"failure capture {time} ({capture['saved']} saved, {capture['failed']} failed, "
        f"{capture['no_engine']} without engine, {capture['missing'] + capture['invalid']} unknown)"
    )
