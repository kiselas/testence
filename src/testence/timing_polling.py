"""Timing of folded API requests and independent state observations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def measured_ms(value: Any) -> float | None:
    if type(value) in (float, int) and 0 <= value < 1e15:
        return float(value)
    return None


def _count(value: Any) -> bool:
    return type(value) is int and 0 < value < 10**15


@dataclass
class Polling:
    """Keep the HTTP client's calls separate from the oracle's read attempts."""

    api_events: int = 0
    folded_calls: int = 0
    invalid_polls: int = 0
    first: tuple[Any, ...] | None = None
    observations: int = 0
    attempts: int = 0
    repeated: int = 0
    elapsed_ms: float = 0
    repeated_ms: float = 0
    missing_duration: int = 0
    invalid_attempts: int = 0

    def request(self, event: dict[str, Any]) -> None:
        self.api_events += 1
        # api.polling records the first request normally. Only the last
        # request carries a count, which includes both recorded calls.
        scope = tuple(
            event.get(k) for k in ("worker", "test", "variant_id", "attempt_id", "write_id")
        )
        if "attempts" not in event:
            self.first = scope
            return
        calls = event["attempts"]
        if self.first != scope or not _count(calls) or calls < 2:
            self.invalid_polls += 1
        else:
            self.folded_calls += calls - 2
        self.first = None

    def observe(self, detail: Any) -> None:
        self.observations += 1
        if not isinstance(detail, dict):
            detail = {}
        attempts = detail.get("attempts")
        elapsed = measured_ms(detail.get("elapsed_ms"))
        if elapsed is None:
            self.missing_duration += 1
        else:
            self.elapsed_ms += elapsed
        if not _count(attempts):
            self.invalid_attempts += 1
        else:
            self.attempts += attempts
            if attempts > 1:
                self.repeated += 1
                if elapsed is not None:
                    self.repeated_ms += elapsed


def polling_row(samples: list[Polling], *, complete: bool) -> dict[str, Any]:
    records = sum(p.api_events for p in samples)
    invalid = sum(p.invalid_polls for p in samples)
    folded = sum(p.folded_calls for p in samples) if complete and not invalid else None
    n = sum(p.observations for p in samples)
    missing = sum(p.missing_duration for p in samples)
    bad = sum(p.invalid_attempts for p in samples)
    timed = complete and n > 0 and not missing
    counted = complete and not bad
    repeated = sum(p.repeated for p in samples) if counted else None
    return {
        "api_events": records,
        "api_calls": records + folded if folded is not None else None,
        "folded_calls": folded,
        "invalid_polls": invalid,
        "observations": n,
        "attempts": sum(p.attempts for p in samples) if counted else None,
        "elapsed_ms": round(sum(p.elapsed_ms for p in samples), 1) if timed else None,
        "repeated": repeated,
        "repeated_ms": round(sum(p.repeated_ms for p in samples), 1)
        if timed and repeated
        else None,
        "missing_duration": missing,
        "invalid_attempts": bad,
    }
