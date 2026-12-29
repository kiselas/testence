"""Count native visibility and text waits without charging their time twice."""

from __future__ import annotations

from itertools import accumulate
from typing import Any

_FIELDS = ("measured", "repeated", "timeouts", "requested_ms", "elapsed_us")
PROBE_OPS = {
    "visibility_probes": "expect_visible",
    "hidden_probes": "expect_hidden",
    "text_probes": "expect_text",
}
OP_PROBES = {op: key for key, op in PROBE_OPS.items()}

# Each text schedule ends with five 250 ms windows and a driver-specific tail.
# Keep the offline reader independent of the installed browser package.
_TEXT_PREFIXES = frozenset(
    (i, total)
    for head in (
        (15, 85, 100, 100, 250),
        (100, 100, 100, 250),
        (99, 99, 102, 250),
        (99, 240, 245),
    )
    for tail in ((2450,) * 3, (375,) * 21)
    for i, total in enumerate(accumulate(head + (250,) * 5 + tail), 1)
)
_MAX_TEXT_BUDGET = max(total for _, total in _TEXT_PREFIXES)


def _text_budget(repeated: int, timeouts: int, requested_ms: int) -> bool:
    if not repeated:
        return timeouts == requested_ms == 0
    if repeated == 1:
        return (timeouts, requested_ms) in _TEXT_PREFIXES
    if repeated == 2:
        return any((timeouts - n, requested_ms - ms) in _TEXT_PREFIXES for n, ms in _TEXT_PREFIXES)
    extra = timeouts - repeated
    if extra == 0:
        # First probes are 15, 99 or 100 ms. Express the deficit from all
        # 100 ms probes with the fewest 85 ms and 1 ms reductions.
        deficit = 100 * repeated - requested_ms
        return deficit >= 0 and sum(divmod(deficit, 85)) <= repeated
    if not 0 < extra <= 30 * repeated:
        return False
    # Aggregation loses the per-wait split. The row schedule can reach
    # the long tail first, after eight timeouts. Concentrating the extra
    # probes in one check gives a conservative upper bound.
    tail = min(extra, 7) * 250 + max(extra - 7, 0) * 2450
    return (
        15 * repeated + 85 * extra
        <= requested_ms
        <= min(100 * repeated + tail, _MAX_TEXT_BUDGET * repeated)
    )


def _valid(
    measured: int,
    repeated: int,
    timeouts: int,
    requested_ms: int,
    elapsed_us: int,
    *,
    key: str,
) -> bool:
    if not (
        0 < measured < 10**15
        and 0 <= repeated <= measured
        and 0 <= elapsed_us < 10**21
        and bool(repeated) == bool(elapsed_us)
    ):
        return False
    if key == "hidden_probes":
        # A hidden wait can exhaust three 100 ms windows then six 250 ms
        # windows. Only checks with all three short windows can reach long ones.
        long, remainder = divmod(requested_ms - 100 * timeouts, 150)
        short = timeouts - long
        return (
            remainder == 0
            and repeated <= short <= 3 * repeated
            and 0 <= long <= 6 * ((short - repeated) // 2)
        )
    if key == "text_probes":
        return _text_budget(repeated, timeouts, requested_ms)
    return (
        repeated <= timeouts <= repeated * 30
        and 100 * timeouts <= requested_ms <= 100 * repeated + 2450 * (timeouts - repeated)
        and requested_ms % 25 == 0
    )


def sample(entry: dict[str, Any], *, key: str = "visibility_probes") -> tuple[int, int, int] | None:
    raw = entry.get(key)
    if (
        entry.get("ok") is True
        and entry.get("op") == PROBE_OPS[key]
        and isinstance(raw, tuple)
        and len(raw) == 3
        and all(type(v) is int for v in raw)
        and _valid(1, int(raw[0] > 0), *raw, key=key)
    ):
        return raw[0], raw[1], raw[2]
    return None


def add(group: dict[str, Any], value: tuple[int, int, int], *, key: str) -> None:
    timeouts, budget, elapsed = value
    row = group.get(key)
    if row is None:
        row = group[key] = dict.fromkeys(_FIELDS, 0)
    row["measured"] += 1
    if timeouts:
        row["repeated"] += 1
        row["timeouts"] += timeouts
        row["requested_ms"] += budget
        row["elapsed_us"] += elapsed


def read(op: str, raw: Any, ok: tuple[int, int] | None, *, key: str) -> bool:
    if (
        op != PROBE_OPS[key]
        or not ok
        or not isinstance(raw, dict)
        or raw.keys() != set(_FIELDS)
        or not all(type(v) is int for v in raw.values())
        or not _valid(**raw, key=key)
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
