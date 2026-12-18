"""Count open() router probes without inferring their outcome from a URL or duration."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .timing_polling import measured_ms

_OUTCOMES = ("fallback", "mutation", "error", "unknown")


def summarize_probes(ledger: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Only the probe time. A subsequent document load has its own goto timer."""
    rows: dict[str, dict[str, float]] = {}
    for entry in ledger:
        if entry["op"] != "open(navigate)":
            continue
        outcome = entry.get("router_probe")
        if entry.get("ok") is False:
            outcome = "error"
        elif outcome not in ("mutation", "fallback") or entry.get("ok") is not True:
            outcome = "unknown"
        row = rows.setdefault(outcome, {"n": 0, "ms": 0.0})
        row["n"] += 1
        row["ms"] = round(row["ms"] + entry["ms"], 1)
    return rows


@dataclass
class RouterProbes:
    counts: Counter[str] = field(default_factory=Counter)
    times: dict[str, float] = field(default_factory=dict)
    invalid: bool = False

    def observe(self, event: dict[str, Any]) -> None:
        ops = event.get("by_op")
        if not isinstance(ops, dict) or "open(navigate)" not in ops:
            if "router_probes" in event or not isinstance(ops, dict):
                self.invalid = True
            return
        total = ops["open(navigate)"]
        # Earlier ledgers have just the total. Even an apparent match in
        # top-five waits cannot account for every operation in a long test.
        rows = event.get("router_probes", {"unknown": total})
        if not isinstance(total, dict) or not isinstance(rows, dict) or not rows:
            self.invalid = True
            return
        n = 0
        ms = 0.0
        for key, row in rows.items():
            if key not in _OUTCOMES or not isinstance(row, dict):
                self.invalid = True
                return
            count = row.get("n")
            elapsed = measured_ms(row.get("ms"))
            if type(count) is not int or count < 1 or elapsed is None:
                self.invalid = True
                return
            n += count
            ms += elapsed
            self.counts[key] += count
            self.times[key] = self.times.get(key, 0.0) + elapsed
        if (
            type(total.get("n")) is not int
            or total["n"] != n
            or measured_ms(total.get("ms")) != round(ms, 1)
        ):
            self.invalid = True


def probe_row(
    samples: Iterable[RouterProbes], *, complete: bool
) -> dict[str, dict[str, float]] | None:
    if not complete:
        return None
    result = {key: {"n": 0, "ms": 0.0} for key in _OUTCOMES}
    for sample in samples:
        if sample.invalid:
            return None
        for key, count in sample.counts.items():
            result[key]["n"] += count
            result[key]["ms"] = round(result[key]["ms"] + sample.times[key], 1)
    return result
