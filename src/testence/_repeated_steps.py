"""Offline timing only. Labels identify candidates, never proof or duplicate actions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .timing_bindings import selection_mode


@dataclass(slots=True)
class _Group:
    worker: str | None
    seq: int | None
    count: int = 0
    total: int = 0
    largest: int = 0


class RepeatedSteps:
    """Rank successful step labels by exclusive time outside the largest observation."""

    def __init__(self, capacity: int = 4096) -> None:
        self.capacity = capacity
        self.groups: dict[tuple[str, str | None, str | None, str | None], _Group] = {}
        self.omitted = 0

    def add(self, start: dict[str, Any], end: dict[str, Any], self_ms: float) -> None:
        """Receive a matched pair and validated exclusive milliseconds rounded to 0.1 ms."""
        if end.get("status") != "ok":
            return
        intent, target = start.get("intent"), start.get("target")
        operation = end.get("operation")
        method = operation.get("method") if isinstance(operation, dict) else None
        if (
            not isinstance(intent, str)
            or not intent.strip()
            or (operation is not None and not isinstance(operation, dict))
            or (target is not None and not isinstance(target, str))
            or (method is not None and not isinstance(method, str))
            or len(intent) + len(target or "") + len(method or "") > 1024
            or start.get("step") != end.get("step")
            or start.get("case_id") != end.get("case_id")
            or start.get("variant_id") != end.get("variant_id")
            or start.get("proof_id") != end.get("proof_id")
        ):
            self.omitted += 1
            return
        opening = start.get("operation")
        mode = None
        if method == "select" or (isinstance(opening, dict) and opening.get("method") == "select"):
            mode = selection_mode(operation)
            if (
                mode not in ("label", "value")
                or mode != selection_mode(opening)
                or len(intent) + len(target or "") + len("select") + len(mode) > 1024
            ):
                self.omitted += 1
                return
        key = (intent, target, method, mode)
        if (group := self.groups.get(key)) is None:
            if len(self.groups) >= self.capacity:
                self.omitted += 1
                return
            worker = end.get("worker")
            if worker in (None, ""):
                worker = "controller"
            seq = end.get("seq")
            if not isinstance(worker, str) or not re.fullmatch(r"controller|gw[0-9]{1,9}", worker):
                worker = None
            if type(seq) is not int or not 0 < seq < 2**63:
                seq = None
            group = self.groups[key] = _Group(worker, seq)
        ticks = round(self_ms * 10)
        group.count += 1
        group.total += ticks
        group.largest = max(group.largest, ticks)

    def result(self, limit: int) -> dict[str, Any]:
        ranked = sorted(
            (g for g in self.groups.values() if g.count >= 2),
            key=lambda g: g.total - g.largest,
            reverse=True,
        )
        return {
            "groups": len(ranked),
            "omitted_steps": self.omitted,
            "rows": [
                {
                    "count": g.count,
                    "self_ms": g.total / 10,
                    "max_self_ms": g.largest / 10,
                    "outside_largest_ms": (g.total - g.largest) / 10,
                    "sample_worker": g.worker,
                    "sample_seq": g.seq,
                }
                for g in ranked[:limit]
            ],
        }


def render_repeats(repeats: dict[str, Any], top: int) -> list[str]:
    lines = []
    for row in repeats.get("rows", [])[:top]:
        worker, seq = row["sample_worker"], row["sample_seq"]
        example = f"  step.end {worker} seq={seq}" if worker and seq else ""
        lines.append(
            f"  repeated label x{row['count']} (ok)  {row['self_ms']:.1f} ms self  "
            f"{row['outside_largest_ms']:.1f} ms excluding largest{example}"
        )
    if repeats.get("omitted_steps"):
        lines.append(f"  Partial repeat counts. Omitted ok steps: {repeats['omitted_steps']}")
    return lines
