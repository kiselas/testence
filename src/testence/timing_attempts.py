"""Completed attempts and directly measured failure pack costs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .timing_polling import measured_ms

_ID = ("project_id", "run_id", "case_id", "variant_id", "attempt_id", "proof_id")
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

    def observe(self, event: dict[str, Any]) -> None:
        worker = str(event.get("worker") or "controller")
        test = event.get("nodeid") or event.get("test")
        identity = (test, *(event.get(key) for key in _ID))
        if not test or event.get("synthetic"):
            self.invalid = True
        if event["kind"] == "test.start":
            if worker in self.active:
                self.invalid = True
            proof = event.get("proof_id")
            if isinstance(proof, str) and proof:
                if proof in self.seen:
                    self.invalid = True
                self.seen.add(proof)
            self.active[worker] = identity
            return
        duration = measured_ms(event.get("duration_ms"))
        if self.active.pop(worker, None) != identity or duration is None:
            self.invalid = True
            return
        self.completed += 1
        self.elapsed += duration
        self.counts[self._capture(event, duration)] += 1

    def _capture(self, event: dict[str, Any], duration: float) -> str:
        if "failure_capture" not in event:
            return "missing"
        capture = event["failure_capture"]
        if not isinstance(capture, dict):
            return "invalid"
        status = capture.get("status")
        if not isinstance(status, str) or bool(event.get("pack")) != (status == "saved"):
            return "invalid"
        if status in ("no_engine", "not_requested"):
            return "invalid" if "duration_ms" in capture else status
        ms = measured_ms(capture.get("duration_ms"))
        if status not in ("saved", "failed") or ms is None or ms > duration:
            return "invalid"
        self.capture_ms += ms
        return status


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
