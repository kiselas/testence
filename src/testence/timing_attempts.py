"""Completed attempts and directly measured failure pack costs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .timing_polling import measured_ms

_STATUSES = ("saved", "failed", "not_requested", "no_engine", "missing", "invalid")


def attempt_identity(event: dict[str, Any]) -> tuple[Any, ...]:
    return (
        event.get("nodeid") or event.get("test"),
        event.get("project_id"),
        event.get("run_id"),
        event.get("case_id"),
        event.get("variant_id"),
        event.get("attempt_id"),
        event.get("proof_id"),
    )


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
        identity = attempt_identity(event)
        proof = event.get("proof_id")
        if not identity[0] or event.get("synthetic"):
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
        settle = None
        for scope in scopes:
            if scope.active.pop(worker, None) != identity or duration is None:
                scope.invalid = True
                continue
            if capture is None:
                capture = _capture(event, duration)
                if capture[0] in ("saved", "failed"):
                    settle = _settle(event["failure_capture"], capture[1])
                elif (
                    capture[0] in ("not_requested", "no_engine")
                    and "settle" in event["failure_capture"]
                ):
                    settle = ("invalid_settle", 0)
            status, ms = capture
            scope.completed += 1
            scope.elapsed += duration
            scope.capture_ms += ms
            scope.counts[status] += 1
            if settle is not None:
                scope.counts[settle[0]] += 1
                scope.counts["settle_tenths"] += settle[1]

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


def _settle(capture: dict[str, Any], elapsed: float) -> tuple[str, int] | None:
    """Only the call made while assembling the pack can supply this measurement."""
    if "settle" not in capture:
        return None
    sample = capture["settle"]
    if isinstance(sample, dict) and type(sample.get("settled")) is bool:
        ms = measured_ms(sample.get("duration_ms"))
        if ms is not None and ms <= elapsed and ms == round(ms, 1):
            return ("settled" if sample["settled"] else "unconfirmed"), round(ms * 10)
    return "invalid_settle", 0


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
    capture: dict[str, Any] = {s: counts[s] for s in _STATUSES}
    capture["ms"] = None if counts["invalid"] or counts["missing"] else round(capture_ms, 1)
    if "settle_tenths" in counts and not counts["invalid_settle"] and capture["ms"] is not None:
        measured = counts["settled"] + counts["unconfirmed"]
        capture["settle"] = {
            "ms": counts["settle_tenths"] / 10,
            "settled": counts["settled"],
            "unconfirmed": counts["unconfirmed"],
            "unmeasured": counts["saved"] + counts["failed"] - measured,
        }
    return {"completed": completed, "ms": round(elapsed, 1), "failure_capture": capture}


def render_settle(capture: dict[str, Any]) -> str:
    if not (sample := capture.get("settle")):
        return ""
    return (
        f", including pack settle {sample['ms']:.1f} ms "
        f"({sample['settled']} settled, {sample['unconfirmed']} unconfirmed, "
        f"{sample['unmeasured']} unmeasured)"
    )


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
        f"{render_settle(capture)}"
    )
