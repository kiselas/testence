"""Numeric hints from bounded browser traffic digests. Never retain a route or body."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass
class BrowserReads:
    """Count within each net event. Neither a URL identity nor a request timer."""

    digests: int = 0
    invalid: int = 0
    at_limit: int = 0
    groups: int = 0
    gets: int = 0
    repeated_groups: int = 0

    def observe(self, event: dict[str, Any]) -> None:
        from .oracle_suggest import _MAX_READS, _SAFE_METHODS

        self.digests += 1
        reads = event.get("reads")
        if (
            event.get("capture_incomplete", False) is not False
            or not isinstance(reads, list)
            or len(reads) > _MAX_READS
        ):
            self.invalid += 1
            return
        self.at_limit += int(len(reads) == _MAX_READS)
        counts = []
        seen: set[tuple[str, str]] = set()
        for row in reads:
            if not isinstance(row, dict):
                self.invalid += 1
                return
            method, path, n = row.get("method"), row.get("path"), row.get("n")
            if (
                not isinstance(method, str)
                or method not in _SAFE_METHODS
                or not isinstance(path, str)
                or not path
                or (method, path) in seen
                or type(n) is not int
                or not 0 < n < 10**15
            ):
                self.invalid += 1
                return
            seen.add((method, path))
            if method == "GET":
                counts.append(n)
        self.groups += len(counts)
        self.gets += sum(counts)
        self.repeated_groups += sum(n > 1 for n in counts)


def browser_row(rows: Iterable[BrowserReads], *, complete: bool) -> dict[str, int | None] | None:
    data = [r for r in rows if r.digests]
    if not data:
        return None
    invalid = sum(r.invalid for r in data)
    known = complete and not invalid
    groups = sum(r.groups for r in data)
    gets = sum(r.gets for r in data)
    return {
        "digests": sum(r.digests for r in data),
        "invalid": invalid,
        "at_limit": sum(r.at_limit for r in data),
        "gets": gets if known else None,
        "groups": groups if known else None,
        "repeated_groups": sum(r.repeated_groups for r in data) if known else None,
        "additional_gets": gets - groups if known else None,
    }


def render_browser(row: dict[str, Any] | None) -> str:
    if not row:
        return "no digest"
    if row["gets"] is None:
        return "unknown (incomplete run or invalid digest)"
    suffix = f", {row['at_limit']} at group limit" if row["at_limit"] else ""
    return (
        f"{row['gets']} recorded GETs, {row['additional_gets']} additional "
        f"within {row['repeated_groups']} repeated path groups{suffix}"
    )
