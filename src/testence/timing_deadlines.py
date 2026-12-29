"""Bounded summaries of successful checks with an observed confirmation deadline."""

from __future__ import annotations

from typing import Any

# Only calls that check the reply time against one host deadline.
OPERATIONS = frozenset(
    {
        "expect_visible",
        "expect_settled",
        "box",
        "expect_hidden",
        "expect_text",
        "expect_count",
        "expect_value",
        "expect_enabled",
        "expect_disabled",
        "expect_checked",
        "expect_unchecked",
        "expect_attribute",
        "expect_url",
        "wait_for_value",
        "wait_for_view",
        "wait_for_content",
    }
)
Summary = dict[str, int]


def _valid(limit: Any, left: Any) -> bool:
    return (
        type(limit) is int
        and 0 < limit < 10**12
        and type(left) is int
        and 0 <= left <= limit * 1000
    )


def confirmation(entry: dict[str, Any]) -> tuple[int, int] | None:
    value = entry.get("confirmation")
    if (
        entry.get("ok") is True
        and entry["op"] in OPERATIONS
        and isinstance(value, tuple)
        and len(value) == 2
        and _valid(*value)
    ):
        return value[0], value[1]
    return None


def merge(
    target: dict[str, Any], key: str, timeout_ms: int, remaining_us: int, measured: int, near: int
) -> None:
    """Keep the smallest remaining fraction. Break ties by absolute margin."""
    row = target.get(key)
    if row is None:
        target[key] = dict(
            timeout_ms=timeout_ms, remaining_us=remaining_us, measured=measured, near=near
        )
        return
    row["measured"] += measured
    row["near"] += near
    if (remaining_us * row["timeout_ms"], remaining_us) < (
        row["remaining_us"] * timeout_ms,
        row["remaining_us"],
    ):
        row["timeout_ms"] = timeout_ms
        row["remaining_us"] = remaining_us


def read(target: dict[str, Summary], op: str, row: Any, successful: tuple[int, int] | None) -> bool:
    if (
        op not in OPERATIONS
        or not successful
        or not isinstance(row, dict)
        or row.keys() != {"measured", "near", "timeout_ms", "remaining_us"}
    ):
        return False
    count, tenths = successful
    measured, near = row["measured"], row["near"]
    limit, left = row["timeout_ms"], row["remaining_us"]
    if not (
        type(measured) is int
        and type(near) is int
        and 0 <= near <= measured <= count
        and measured
        and _valid(limit, left)
        and bool(near) == (left <= limit * 100)
        # One rounded ledger sample must cover the closest confirmation.
        and limit * 1000 - left <= tenths * 100 + 51
    ):
        return False
    merge(target, op, limit, left, measured, near)
    return True


def describe(op: str, row: dict[str, Any]) -> str:
    return (
        f"{op} {row['near']}/{row['measured']} measured successes at >=90% of timeout, "
        f"{row['remaining_ms']:.3f} ms left of {row['timeout_ms']} ms"
    )


def ranked(tests: list[dict[str, Any]], top: int) -> list[str]:
    rows = []
    for test in tests:
        for op, row in (test.get("wait_outcomes") or {}).get("deadlines", {}).items():
            if row["near"]:
                rows.append(
                    (
                        row["remaining_ms"] / row["timeout_ms"],
                        row["remaining_ms"],
                        test["test"],
                        op,
                        row,
                    )
                )
    rows.sort(key=lambda item: item[:4])
    return [f"    {name}  {describe(op, row)}" for _, _, name, op, row in rows[:top]]
