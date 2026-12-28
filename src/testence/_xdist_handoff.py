"""Controller-only observation of pytest-xdist's each scheduler after a crash."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any


@dataclass
class ParkedQueue:
    source: str
    first: int
    selected: int
    pending: list[int]
    owners: dict[Any, list[int]]

    @classmethod
    def capture(cls, sched: Any, node: Any, crashitem: str) -> ParkedQueue | None:
        # Private layout. Support only the exact implementation we inspected.
        # Unknown versions and custom schedulers keep the full obligations.
        if getattr(sys.modules.get("xdist"), "__version__", None) != "3.8.0" or type(
            sched
        ) is not getattr(sys.modules.get("xdist.scheduler.each"), "EachScheduling", None):
            return None
        removed = getattr(sched, "_removed2pending", None)
        collections = getattr(sched, "node2collection", None)
        owners = getattr(sched, "node2pending", None)
        if (
            not isinstance(removed, dict)
            or not isinstance(collections, dict)
            or not isinstance(owners, dict)
        ):
            return None
        source = getattr(getattr(node, "gateway", None), "id", None)
        if not isinstance(source, str) or not source or source == "controller":
            return None
        pending = removed.get(node)
        items = collections.get(node)
        if not isinstance(pending, list) or not pending or not isinstance(items, list):
            return None
        first = len(items) - len(pending)
        if first < 1 or items[first - 1] != crashitem:
            return None
        if any(type(i) is not int or i != n for n, i in enumerate(pending, first)):
            return None
        return cls(source, first, len(items), pending, owners)

    def transferred_to(self, node: Any) -> bool:
        # pytest_testnodedown runs before remove_node. Even after all items
        # finished, the scheduler still owns this exact (now empty) list.
        return self.owners.get(node) is self.pending
