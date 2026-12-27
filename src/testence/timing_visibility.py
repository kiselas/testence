"""Count native visibility and text waits without charging their time twice."""

from __future__ import annotations

from itertools import accumulate
from typing import Any

_FIELDS = ("measured", "repeated", "timeouts", "requested_ms", "elapsed_us")

# Accept only prefixes of the split or paced schedule on the two drivers.
# Keep the offline reader independent of the installed browser package.
_TEXT_PREFIXES = frozenset(
    (i, total)
    for head in ((15, 85), (100,))
    for tail in ((2450,) * 3, (375,) * 21)
    for i, total in enumerate(accumulate(head + (100, 100) + (250,) * 6 + tail), 1)
)


def _text_budget(repeated: int, timeouts: int, requested_ms: int) -> bool:
    if not repeated:
        return timeouts == requested_ms == 0
    if repeated == 1:
        return (timeouts, requested_ms) in _TEXT_PREFIXES
    # Aggregation loses the per-wait split. Enforce necessary bounds only.
    extra = timeouts - repeated
    if extra == 0:
        return (
            15 * repeated <= requested_ms <= 100 * repeated
            and (requested_ms - 15 * repeated) % 85 == 0
        )
    if not 0 < extra <= 30 * repeated or requested_ms % 5:
        return False
    # No schedule can reach a 250 ms window before its fourth probe
    # or a long window before its tenth. Concentrating all extra probes
    # in one check gives an upper bound because windows never shrink.
    tail = min(extra, 2) * 100 + min(max(extra - 2, 0), 6) * 250 + max(extra - 8, 0) * 2450
    return 15 * repeated + 85 * extra <= requested_ms <= min(100 * repeated + tail, 9675 * repeated)


def _valid(
    measured: int,
    repeated: int,
    timeouts: int,
    requested_ms: int,
    elapsed_us: int,
    *,
    text: bool = False,
) -> bool:
    if not (
        0 < measured < 10**15
        and 0 <= repeated <= measured
        and 0 <= elapsed_us < 10**21
        and bool(repeated) == bool(elapsed_us)
    ):
        return False
    if text:
        return _text_budget(repeated, timeouts, requested_ms)
    return (
        repeated <= timeouts <= repeated * 30
        and 100 * timeouts <= requested_ms <= 100 * repeated + 2450 * (timeouts - repeated)
        and requested_ms % 25 == 0
    )


def sample(entry: dict[str, Any], *, text: bool = False) -> tuple[int, int, int] | None:
    raw = entry.get("text_probes" if text else "visibility_probes")
    if (
        entry.get("ok") is True
        and entry.get("op") == ("expect_text" if text else "expect_visible")
        and isinstance(raw, tuple)
        and len(raw) == 3
        and all(type(v) is int for v in raw)
        and _valid(1, int(raw[0] > 0), *raw, text=text)
    ):
        return raw[0], raw[1], raw[2]
    return None


def add(group: dict[str, Any], value: tuple[int, int, int], *, text: bool = False) -> None:
    timeouts, budget, elapsed = value
    key = "text_probes" if text else "visibility_probes"
    row = group.get(key)
    if row is None:
        row = group[key] = dict.fromkeys(_FIELDS, 0)
    row["measured"] += 1
    if timeouts:
        row["repeated"] += 1
        row["timeouts"] += timeouts
        row["requested_ms"] += budget
        row["elapsed_us"] += elapsed


def read(op: str, raw: Any, ok: tuple[int, int] | None, *, text: bool = False) -> bool:
    if (
        op != ("expect_text" if text else "expect_visible")
        or not ok
        or not isinstance(raw, dict)
        or raw.keys() != set(_FIELDS)
        or not all(type(v) is int for v in raw.values())
        or not _valid(**raw, text=text)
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
