"""Private comparison coordinates for browser writes, interventions and waits."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .timing_waits import WaitOutcomes

NETWORK_WAITS = frozenset({"wait_for_request", "wait_for_response", "wait_for_ws"})
Event = dict[str, Any]


class NetworkWorkload:
    """Track only per-attempt work. The caller hashes rows before returning a report."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, ...]] = []
        self.issues: set[str] = set()
        self.seen: set[tuple[str, ...]] = set()
        self.markers: Counter[tuple[str, ...]] = Counter()
        self.writes = self.waits = self.interventions = 0

    def observe(
        self, event: Event, owner: tuple[str, str, str], *, waits: WaitOutcomes | None = None
    ) -> None:
        """Receive a row bound to the same active attempt as the DSL steps."""
        kind = event["kind"]
        prefix = (*owner, kind)
        if kind in {"net", "test.waits"}:
            if prefix in self.seen:
                self.issues.add("duplicate_network_summary")
                return
            self.seen.add(prefix)
            if kind == "net":
                self._writes(prefix, event)
            else:
                self._waits(prefix, event, waits)
            return
        # A registered route can answer no requests. Count it independently.
        action = event.get("action" if kind == "websocket.gated" else "outcome")
        source = event.get("source", "dsl")
        method = event.get("method", "")
        if (
            not all(isinstance(v, str) for v in (action, source, method))
            or not action
            or not source
        ):
            self.issues.add("invalid_network_marker")
            return
        frame_counts: tuple[str, ...] = ()
        if kind == "websocket.gated":
            keys = (
                ("sockets", "dropped", "delivered")
                if action == "summary"
                else ("dropped",)
                if action == "online"
                else ()
            )
            if any(type(event.get(k)) is not int or event[k] < 0 for k in keys):
                self.issues.add("invalid_network_marker")
                return
            frame_counts = tuple(str(event[k]) for k in keys)
        self.markers[owner] += 1
        self.interventions += 1
        self.rows.append((*prefix, str(self.markers[owner]), source, method, action, *frame_counts))

    def _waits(self, prefix: tuple[str, ...], event: Event, outcomes: WaitOutcomes | None) -> None:
        # A mixed network/UI summary is validated as a whole by the caller.
        if outcomes is None or outcomes.invalid:
            self.issues.add("invalid_network_waits")
            return
        for name, group in event["by_op"].items():
            if name not in NETWORK_WAITS:
                continue
            self.waits += group["n"]
            for result, part in group.get("outcomes", {"unknown": group}).items():
                if result == "unknown":
                    self.issues.add("unknown_network_wait_outcome")
                self.rows.append((*prefix, name, result, str(part["n"])))

    def _writes(self, prefix: tuple[str, ...], event: Event) -> None:
        from .oracle_suggest import _MAX_MUTATIONS, _SAFE_METHODS

        rows = event.get("mutations")
        if event.get("capture_incomplete", False) is not False:
            self.issues.add("incomplete_network_capture")
        if not isinstance(rows, list) or len(rows) > _MAX_MUTATIONS:
            self.issues.add("invalid_network_writes")
            return
        if len(rows) == _MAX_MUTATIONS:
            # At the digest cap we cannot distinguish exact fit from truncation.
            self.issues.add("network_write_limit")
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                self.issues.add("invalid_network_writes")
                continue
            method, path, status = row.get("method"), row.get("path"), row.get("status")
            failure = row.get("failure")
            if (
                not isinstance(method, str)
                or not method
                or method != method.strip().upper()
                or method in _SAFE_METHODS
                or not isinstance(path, str)
                or not path
                or (failure is not None and (not isinstance(failure, str) or not failure))
                or (status is not None and (type(status) is not int or not 100 <= status <= 599))
                or (status is None) != (failure is not None)
                or ("mocked" in row and type(row["mocked"]) is not bool)
            ):
                self.issues.add("invalid_network_writes")
                continue
            if "mocked" not in row:
                self.issues.add("unknown_network_mock_origin")
            origin = str(row.get("mocked", "unknown"))
            self.writes += 1
            self.rows.append((*prefix, str(index), method, path, str(status), origin))
