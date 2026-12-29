"""Fixture time overlaps pytest phases. Numeric summaries never include author labels."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

_SCOPES = ("session", "package", "module", "class", "function")
_COUNTS = (
    "setups",
    "teardowns",
    "callbacks",
    "setup_failed",
    "setup_skipped",
    "teardown_failed",
    "teardown_skipped",
)
_FIELDS = (*_COUNTS, "setup_ns", "teardown_ns")


def fixture_name(name: Any) -> str:
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,127}", name):
        return name
    return "<other>"


def _valid(row: Any) -> bool:
    if (
        not isinstance(row, dict)
        or row.get("scope") not in _SCOPES
        or not isinstance(row.get("name"), str)
    ):
        return False
    if not all(type(row.get(k)) is int and 0 <= row[k] < 2**63 for k in _FIELDS):
        return False
    return bool(
        row["setups"]
        and row["setup_failed"] + row["setup_skipped"] <= row["setups"]
        and row["teardown_failed"] + row["teardown_skipped"] <= row["teardowns"] <= row["setups"]
        and row["teardowns"] <= row["callbacks"]
        and (row["teardowns"] or not (row["callbacks"] or row["teardown_ns"]))
    )


def _totals(group: Counter[str]) -> dict[str, Any]:
    return {
        **{k: group[k] for k in _COUNTS},
        "setup_ms": round(group["setup_ns"] / 1e6, 3),
        "teardown_ms": round(group["teardown_ns"] / 1e6, 3),
        "ms": round((group["setup_ns"] + group["teardown_ns"]) / 1e6, 3),
    }


def fixture_report(
    shards: Iterable[Any], *, complete: bool, names: bool = False
) -> dict[str, Any] | None:
    if not complete:
        return None
    scopes: dict[str, Counter[str]] = defaultdict(Counter)
    labels: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    total: Counter[str] = Counter()
    for shard in shards:
        if not isinstance(shard, list):
            return None
        seen: set[tuple[str, str]] = set()
        for row in shard:
            if not _valid(row):
                return None
            scope = row["scope"]
            key = (scope, fixture_name(row["name"]))
            if key in seen:
                return None
            seen.add(key)
            values = {k: row[k] for k in _FIELDS}
            scopes[scope].update(values)
            total.update(values)
            if names:
                labels[key].update(values)
    if not total:
        return None
    result = {
        **_totals(total),
        "by_scope": [
            {"scope": scope, **_totals(scopes[scope])} for scope in _SCOPES if scope in scopes
        ],
    }
    if names:
        rows = [
            {"name": name, "scope": s, **_totals(counts)} for (s, name), counts in labels.items()
        ]
        result["by_fixture"] = sorted(rows, key=lambda r: -r["ms"])
    return result


def render_fixtures(summary: dict[str, Any] | None, top: int, label: str = "fixtures") -> list[str]:
    if not summary:
        return []
    lines = [f"{label}: exclusive setup / finalizers, already inside run time"]
    for row in summary["by_fixture"][:top]:
        failures = row["setup_failed"] + row["teardown_failed"]
        suffix = f", {failures} failed" if failures else ""
        lines.append(
            f"  {row['setup_ms']:.3f} / {row['teardown_ms']:.3f} ms  "
            f"{row['scope']} {row['name']} ({row['setups']} setups, {row['teardowns']} teardowns{suffix})"
        )
    return lines
