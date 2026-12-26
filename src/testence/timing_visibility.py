"""Count native visibility waits without charging their time twice."""

from __future__ import annotations

from typing import Any

_FIELDS = ("measured", "repeated", "timeouts", "requested_ms", "elapsed_us")


def _valid(measured: int, repeated: int, timeouts: int, requested_ms: int, elapsed_us: int) -> bool:
    # Each successful check has one final call. Only exhausted probes
    # precede it. The longest supported schedule has 30 bounded windows.
    return (
        0 < measured < 10**15
        and 0 <= repeated <= measured
        and repeated <= timeouts <= repeated * 30
        and 100 * timeouts <= requested_ms <= 100 * repeated + 2450 * (timeouts - repeated)
        and requested_ms % 25 == 0
        and 0 <= elapsed_us < 10**21
        and bool(repeated) == bool(elapsed_us)
    )


def sample(entry: dict[str, Any]) -> tuple[int, int, int] | None:
    raw = entry.get("visibility_probes")
    if (
        entry.get("ok") is True
        and entry.get("op") == "expect_visible"
        and isinstance(raw, tuple)
        and len(raw) == 3
        and all(type(v) is int for v in raw)
        and _valid(1, int(raw[0] > 0), *raw)
    ):
        return raw[0], raw[1], raw[2]
    return None


def add(group: dict[str, Any], value: tuple[int, int, int]) -> None:
    timeouts, budget, elapsed = value
    row = group.get("visibility_probes")
    if row is None:
        row = group["visibility_probes"] = dict.fromkeys(_FIELDS, 0)
    row["measured"] += 1
    if timeouts:
        row["repeated"] += 1
        row["timeouts"] += timeouts
        row["requested_ms"] += budget
        row["elapsed_us"] += elapsed


def read(op: str, raw: Any, ok: tuple[int, int] | None) -> bool:
    if (
        op != "expect_visible"
        or not ok
        or not isinstance(raw, dict)
        or raw.keys() != set(_FIELDS)
        or not all(type(v) is int for v in raw.values())
        or not _valid(**raw)
    ):
        return False
    count, tenths = ok
    # Each duration in the ledger was rounded to 0.1 ms.
    return raw["measured"] <= count and raw["elapsed_us"] <= tenths * 100 + 51 * raw["repeated"]


def report(row: dict[str, int], successes: int) -> dict[str, Any]:
    return dict(
        measured=row["measured"],
        unmeasured=successes - row["measured"],
        repeated=row["repeated"],
        calls=row["measured"] + row["timeouts"],
        timeouts=row["timeouts"],
        requested_ms=row["requested_ms"],
        elapsed_ms=row["elapsed_us"] / 1000,
    )
