"""Remove or corrupt one synthetic signal at a time without writing back any ledger."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from stand.login_inventory import EXPECTED
from stand.login_timing import MISMATCH, is_login, read_events, summary


def challenge(path: Path) -> dict:
    events = read_events(path, serial=True)
    reference = summary(events, serial=True)
    rejected: Counter[str] = Counter()

    def reject(name: str, altered: list[dict]) -> None:
        # Bypass the outer integrity check on purpose. The correlator itself
        # must reject each damaged sequence, even if its envelope were valid.
        try:
            summary(altered, serial=True)
        except ValueError as exc:
            if str(exc) not in {
                MISMATCH,
                "RU form login inventory mismatch",
                "Unexpected route override in an RU login case",
            }:
                raise
            rejected[name] += 1
        else:
            raise AssertionError(f"unnoticed mutation: {name}")

    for i, e in enumerate(events):
        if is_login(e):
            reject("lost_click", events[:i] + events[i + 1 :])
            broken = e | {"operation": e["operation"] | {"producer": "not-a-browser"}}
            reject("foreign_producer", [*events[:i], broken, *events[i + 1 :]])
        if e["kind"] == "net":
            for j, m in enumerate(e["mutations"]):
                if m["path"] == "/api/auth/login" and m["method"] == "POST":
                    mutations = e["mutations"]
                    broken = e | {"mutations": mutations[:j] + mutations[j + 1 :]}
                    reject("lost_primary_post", [*events[:i], broken, *events[i + 1 :]])
        if e["kind"] == "note" and e.get("login_phase") == "end":
            broken = e | {"browser_context": "wrong"}
            reject("crossed_context", [*events[:i], broken, *events[i + 1 :]])
            reject("lost_receipt", events[:i] + events[i + 1 :])
    for key in EXPECTED:
        reject("missing_case", [e for e in events if e.get("case_id") != key])
        reject(
            "route_override", [events[0], {"kind": "network.mocked", "case_id": key}, *events[1:]]
        )
    if summary(events, serial=True) != reference:
        raise AssertionError("input changed")
    return {"diagnostic_only": True, "rejected": dict(rejected), "total": sum(rejected.values())}


if __name__ == "__main__":
    print(json.dumps(challenge(Path(sys.argv[1]))))
