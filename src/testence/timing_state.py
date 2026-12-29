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
    *,
    field: bool = False,
) -> bool:
    # The visible-field loop keeps taking snapshots through the long tail.
    # Other checks switch to a native expectation after at most 21 probes.
    misses = mismatches + timeouts
    if field:
        if timeouts or native or misses >= 10**15 or bool(misses) != bool(repeated):
            return False
    elif misses > 20 * repeated + min(native, repeated):
        return False
    return (
        0 < measured < 10**15
        and 0 <= native <= measured
        and 0 <= repeated <= measured
        and mismatches >= 0
        and timeouts >= 0
        and repeated <= misses
        and 0 <= pauses <= misses
        and 0 <= pause_us < 10**21
        and (pauses > 0 or pause_us == 0)
    )


def sample(entry: dict[str, Any]) -> tuple[int, ...] | None:
    field = "field_probes" in entry
    if field and ("state_probes" in entry or entry.get("op") != "expect_value"):
        return None
    raw = entry.get("field_probes" if field else "state_probes")
    if (
        entry.get("ok") is not True
        or entry.get("op") not in _OPS
        or not isinstance(raw, tuple)
        or len(raw) != len(_COUNTS)
        or not all(type(v) is int for v in raw)
        or not _valid(1, int(bool(raw[0] or raw[1])), *raw, field=field)
    ):
        return None
    ms = measured_ms(entry.get("ms"))
    if ms is None or raw[3] > round(ms * 1000) + 51:
        return None
    return tuple(raw)


def add(group: dict[str, Any], value: tuple[int, ...], *, field: bool = False) -> None:
    key = "field_probes" if field else "state_probes"
    row = group.get(key)
    if row is None:
        row = group[key] = dict.fromkeys(("measured", "repeated", *_COUNTS), 0)
    row["measured"] += 1
    row["repeated"] += int(bool(value[0] or value[1]))
    for key, count in zip(_COUNTS, value, strict=True):
        row[key] += count


def read(
    dest: dict[str, Counter[str]], op: str, group: dict[str, Any], ok: tuple[int, int] | None
) -> bool:
    if op not in _OPS or not ok:
        return False
    # Both paths use the public expect_value label. Validate their partitions
    # separately and reconcile against a single success and duration budget.
    combined: Counter[str] = Counter()
    for key in ("state_probes", "field_probes"):
        if key not in group:
            continue
        raw = group[key]
        field = key == "field_probes"
        if (
            (field and op != "expect_value")
            or not isinstance(raw, dict)
            or raw.keys() != _FIELDS
            or not all(type(v) is int for v in raw.values())
            or not _valid(**raw, field=field)
        ):
            return False
        combined.update(raw)
        if field:
            combined["visible_fields"] = raw["measured"]
    count, tenths = ok
    # Operations are rounded to tenths of a millisecond and pauses to microseconds.
    if (
        combined["measured"] > count
        or combined["pause_us"] > tenths * 100 + 51 * combined["repeated"]
    ):
        return False
    dest.setdefault(op, Counter()).update(combined)
    return True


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
        **({"visible_fields": row["visible_fields"]} if "visible_fields" in row else {}),
    )
