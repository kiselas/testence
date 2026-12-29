"""Controller diagnostics from one integrity-checked, chronological stream."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .evidence.reconcile import _reconcile
from .profiling import Profiler, summarize
from .timing_waits import WaitOutcomes, render_waits, wait_row

_PARTIAL = "  Partial timing data. Wait totals withheld. Check worker boundaries, ledger integrity and wait counts."


def terminal_profile(
    raw: list[dict[str, Any]], *, include_waits: bool
) -> tuple[dict[str, Any], list[str]]:
    """Consume fresh reader-owned rows. Only publish after reconciliation succeeds."""
    events, ends = _reconcile(raw, copy_events=False)
    if not include_waits:
        return summarize(events, limit=3), []

    profiler = Profiler(limit=3)

    # A merged end may belong to a different worker, or be synthetic.
    # Require exactly one physical pair per participant, including the controller.
    finished = Counter(end.get("worker", "controller") for end in ends)
    starts: Counter[str] = Counter()
    damaged = finished["controller"] != 1 or any(
        end.get("synthetic") or end.get("integrity_errors") or end.get("run_status") == "incomplete"
        for end in ends
    )
    waits = WaitOutcomes()
    for event in events:
        profiler.feed(event)
        kind = event["kind"]
        worker = event.get("worker", "controller")
        if (
            worker not in finished
            or event.get("synthetic")
            or kind in ("ledger.damage", "worker.crash")
        ):
            damaged = True
        if kind == "test.waits":
            waits.observe(event)
        elif kind == "run.start":
            starts[worker] += 1
        elif kind == "collection.end" and "xdist_workers" in event:
            expected = event["xdist_workers"]
            if type(expected) is not int or expected < 1 or expected != len(finished) - 1:
                damaged = True
        elif kind == "run.end" and (
            event.get("integrity_errors") or event.get("run_status") == "incomplete"
        ):
            damaged = True

    if (
        damaged
        or waits.invalid
        or starts != finished
        or any(
            not isinstance(worker, str) or not worker or n != 1 for worker, n in finished.items()
        )
    ):
        return profiler.result(), [_PARTIAL]
    return profiler.result(), render_waits(wait_row([waits], complete=True))
