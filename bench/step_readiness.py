"""Measure synthetic save visibility on the host's shared monotonic clock."""

from __future__ import annotations

import json
import math
import time
from collections import defaultdict
from dataclasses import dataclass, field
from statistics import median


@dataclass
class Save:
    delay_ms: int
    prior: str | None
    lost: bool
    accepted: int = field(default_factory=time.monotonic_ns)
    reads: list[int] = field(default_factory=list)

    @property
    def ready(self):
        return self.accepted + self.delay_ms * 1_000_000

    def read(self, current):
        now = time.monotonic_ns()
        self.reads.append(now)
        return self.prior if self.lost or now < self.ready else current


def validate_saves(args, saves, observations, last):
    """Match each server GET to a synchronous read between the two independent checks."""
    samples = []
    assert len(saves) == args.cases * last
    for number in range(args.cases):
        checkpoints = json.loads((args.out / f"marks-{number}.json").read_text(encoding="utf-8"))
        marks = iter(checkpoints)
        attempted = iter(observations[number])
        for revision in range(1, last + 1):
            save = saves[str(number), revision]
            final = revision == last
            if final and args.mode in ("stale", "hidden", "stuck", "vanish"):
                assert not save.reads
                continue
            visible = next(marks)
            assert save.accepted <= visible <= save.reads[0]
            assert len(save.reads) == next(attempted)
            if final and args.mode == "lost":
                assert save.lost
                continue
            confirmed = next(marks)
            assert not save.lost and save.ready <= save.reads[-1] <= confirmed
            assert all(t < save.ready for t in save.reads[:-1])
            first = save.reads[0]
            hit = save.reads[-1]
            samples.append(
                dict(
                    case=number,
                    revision=revision,
                    delay_ms=save.delay_ms,
                    calls=len(save.reads),
                    visible_ms=(visible - save.accepted) / 1e6,
                    first_read_ms=(first - save.accepted) / 1e6,
                    overlap_ms=(min(visible, save.ready) - save.accepted) / 1e6,
                    polling_gap_ms=(hit - max(save.ready, first)) / 1e6,
                    response_ms=(confirmed - hit) / 1e6,
                    ready_to_confirm_ms=(confirmed - save.ready) / 1e6,
                    total_ms=(confirmed - save.accepted) / 1e6,
                )
            )
        assert not list(marks) and not list(attempted)
    return samples


def summarize_saves(samples):
    """Return worker time, not an estimate of wall time."""

    def stats(values):
        return {
            "sum": round(sum(values), 2),
            "p50": round(median(values), 2),
            "p95": round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 2),
        }

    by_delay = defaultdict(list)
    for row in samples:
        by_delay[row["delay_ms"]].append(row["polling_gap_ms"])
    return {
        "confirmed": len(samples),
        "first_read_hits": sum(row["calls"] == 1 for row in samples),
        "calls": sum(row["calls"] for row in samples),
        "ms": {
            name: stats([row[name] for row in samples])
            for name in (samples[0] if samples else ())
            if name.endswith("_ms")
        },
        "polling_gap_ms_by_delay": {str(k): stats(v) for k, v in sorted(by_delay.items())},
    }
