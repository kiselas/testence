"""State polling costs within successful engine calls. No selector or value data."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .timing_polling import measured_ms

_OPS = frozenset(
    {
        "expect_enabled",
        "expect_disabled",
        "expect_checked",
        "expect_unchecked",
        "expect_attribute",
        "expect_value",
    }
)
_COUNTS = ("mismatches", "timeouts", "pauses", "pause_us", "native")
_FIELDS = frozenset(("measured", "repeated", *_COUNTS))


def _valid(
    measured: int,
    repeated: int,
    mismatches: int,
    timeouts: int,
    pauses: int,
    pause_us: int,
    native: int,
) -> bool:
    # Each successful loop has at most 21 probes. Only the native tail can
    # confirm after all 21 failed. Native-only success has zero repeats.
    misses = mismatches + timeouts
    return (
        0 < measured < 10**15
        and 0 <= native <= measured
        and 0 <= repeated <= measured
        and mismatches >= 0
        and timeouts >= 0
        and repeated <= misses <= 20 * repeated + min(native, repeated)
        and 0 <= pauses <= misses
        and 0 <= pause_us < 10**21
        and (pauses > 0 or pause_us == 0)
    )


def sample(entry: dict[str, Any]) -> tuple[int, ...] | None:
    raw = entry.get("state_probes")
    if (
        entry.get("ok") is not True
        or entry.get("op") not in _OPS
        or not isinstance(raw, tuple)
        or len(raw) != len(_COUNTS)
        or not all(type(v) is int for v in raw)
        or not _valid(1, int(bool(raw[0] or raw[1])), *raw)
    ):
        return None
    ms = measured_ms(entry.get("ms"))
    if ms is None or raw[3] > round(ms * 1000) + 51:
        return None
    return tuple(raw)


def add(group: dict[str, Any], value: tuple[int, ...]) -> None:
    row = group.get("state_probes")
    if row is None:
        row = group["state_probes"] = dict.fromkeys(("measured", "repeated", *_COUNTS), 0)
    row["measured"] += 1
    row["repeated"] += int(bool(value[0] or value[1]))
    for key, count in zip(_COUNTS, value, strict=True):
        row[key] += count


def read(op: str, raw: Any, ok: tuple[int, int] | None) -> bool:
    if (
        op not in _OPS
        or not ok
        or not isinstance(raw, dict)
        or raw.keys() != _FIELDS
        or not all(type(v) is int for v in raw.values())
        or not _valid(**raw)
    ):
        return False
    count, tenths = ok
    # Operations are rounded to tenths of a millisecond and pauses to microseconds.
    return raw["measured"] <= count and raw["pause_us"] <= tenths * 100 + 51 * raw["repeated"]


def report(row: Counter[str], successes: int) -> dict[str, Any]:
    return dict(
        measured=row["measured"],
        unmeasured=successes - row["measured"],
        repeated=row["repeated"],
        mismatches=row["mismatches"],
        timeouts=row["timeouts"],
        pauses=row["pauses"],
        pause_ms=row["pause_us"] / 1000,
        native=row["native"],
    )
