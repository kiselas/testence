"""Rank individual engine calls without exporting ledger details."""

from __future__ import annotations

import re
from bisect import insort
from collections.abc import Collection
from typing import Any

from .timing_attempts import AttemptTimes, attempt_identity
from .timing_polling import measured_ms
from .timing_waits import _CONDITIONS, _GROUPED, OPERATIONS

# _emit_waits preserves the first five calls in descending order per attempt.
# Any omitted call has at least five predecessors under the same tie break.
_SAVED = 5
_WORKER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


class WaitPeaks:
    def __init__(self, workers: Collection[str], limit: int) -> None:
        self.workers = workers
        self.limit = min(_SAVED, max(1, limit))
        self.present = False
        self.invalid = False
        self.last: dict[str, tuple[int, str]] = {}
        self.leaders: list[tuple[int, str, int, int, str, str, str]] = []

    def observe(self, event: dict[str, Any], attempts: AttemptTimes, *, valid: bool) -> None:
        """Consume only totals and outcome partitions already validated by WaitOutcomes."""
        self.present |= "top" in event
        if self.invalid:
            return
        worker = event.get("worker")
        seq = event.get("seq")
        proof = event.get("proof_id")
        top = event.get("top")
        if (
            not valid
            or not isinstance(worker, str)
            or not _WORKER.fullmatch(worker)
            or worker not in self.workers
            or type(seq) is not int
            or not 0 < seq < 2**63
            or not isinstance(proof, str)
            or not proof
            or attempts.active.get(worker) != attempt_identity(event)
            or not isinstance(top, list)
            or len(top) != min(_SAVED, event["ops"])
        ):
            self.invalid = True
            return
        previous, last_proof = self.last.get(worker, (0, ""))
        self.last[worker] = seq, proof
        if (
            seq <= previous
            or proof == last_proof
            or not self._read(top, event["by_op"], worker, seq)
        ):
            self.invalid = True

    def _read(self, top: list[Any], groups: dict[str, Any], worker: str, seq: int) -> bool:
        used: dict[tuple[str, str, str], tuple[int, int]] = {}
        cutoff = 10**16
        for rank, entry in enumerate(top, 1):
            if not isinstance(entry, dict) or entry.get("nested_in"):
                return False
            op = entry.get("op")
            ms = measured_ms(entry.get("ms"))
            ok = entry.get("ok")
            if (
                not isinstance(op, str)
                or not op
                or op not in groups
                or ms is None
                or ms != round(ms, 1)
                or ("ok" in entry and type(ok) is not bool)
            ):
                return False
            ticks = round(ms * 10)
            if ticks > cutoff:
                return False
            cutoff = ticks
            outcome = "ok" if ok is True else "failed" if ok is False else "unknown"
            if "outcomes" not in groups[op]:
                outcome = "unknown"
            condition = ""
            if op in _GROUPED and outcome == "ok" and "conditions" in groups[op]:
                condition = entry.get("condition", "unknown")
                if condition not in _CONDITIONS:
                    return False
            partition = op, outcome, condition
            n, elapsed = used.get(partition, (0, 0))
            used[partition] = n + 1, elapsed + ticks
            name = op if op in OPERATIONS else "other"
            key = (-ticks, worker, seq, rank, name, outcome, condition)
            if len(self.leaders) < self.limit or key < self.leaders[-1]:
                insort(self.leaders, key)
                if len(self.leaders) > self.limit:
                    self.leaders.pop()

        # Even an entirely unlisted partition must fit below the last sample.
        for op, group in groups.items():
            parts = group["outcomes"] if "outcomes" in group else {"unknown": group}
            for status, part in parts.items():
                if op in _GROUPED and status == "ok" and "conditions" in group:
                    buckets = group["conditions"].items()
                else:
                    buckets = (("", part),)
                for condition, bucket in buckets:
                    n, elapsed = used.pop((op, status, condition), (0, 0))
                    remaining = bucket["n"] - n
                    if not 0 <= round(bucket["ms"] * 10) - elapsed <= remaining * cutoff:
                        return False
        return not used

    def result(self) -> list[dict[str, Any]] | None:
        if self.invalid:
            return None
        return [
            dict(
                op=op,
                outcome=status,
                ms=-ticks / 10,
                worker=worker,
                seq=seq,
                rank=rank,
                **({"condition": condition} if condition else {}),
            )
            for ticks, worker, seq, rank, op, status, condition in self.leaders
        ]


def render_peaks(document: dict[str, Any], top: int, prefix: str = "") -> list[str]:
    if "slowest_waits" not in document:
        return []
    title = prefix + "slowest individual engine calls"
    rows = document["slowest_waits"]
    if rows is None:
        return [title + " unavailable"]
    return [title + " (included in waits)"] + [
        f"  {row['ms']:.1f} ms  {row['op']} engine={row['outcome']}"
        + (f" condition={row['condition']}" if "condition" in row else "")
        + " "
        f"test.waits {row['worker']} seq={row['seq']} rank={row['rank']}"
        for row in rows[:top]
    ]
