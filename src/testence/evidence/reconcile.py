"""Build one fail-closed logical run from controller and worker ledgers."""

from __future__ import annotations

import os
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from itertools import chain
from typing import Any

from testence.assurance import evaluate_attempt
from testence.evidence.events import is_count
from testence.identity import (
    PYTEST_PROOF_ERROR,
    UNKNOWN_PROJECT_ID,
    AttemptKey,
    attempt_coordinates,
    invalid_pytest_proof,
)
from testence.status import normalize_execution_status

_RUN_STATUS_PRIORITY = {
    "passed": 0,
    "no_tests": 1,
    "incomplete": 2,
    "failed": 2,
    "interrupted": 3,
    "usage_error": 4,
    "internal_error": 5,
    "unknown": 6,
}


class RequestOwners:
    """Locate test client calls by worker before trusting their declared attempt.

    Use the start only for grouping. The original request must still be checked
    against that start, and must never acquire its identity fields as evidence.
    """

    def __init__(self) -> None:
        self.active: dict[str, dict[str, Any]] = {}

    def owner(self, event: dict[str, Any]) -> dict[str, Any]:
        kind = event.get("kind")
        if kind == "test.start":
            self.active[str(event.get("worker"))] = event
        elif kind == "test.end":
            self.active.pop(str(event.get("worker")), None)
        elif kind == "api.request":
            declared = self.active.get(str(event.get("worker")))
            if declared is None:
                return event
            if len(self.active) > 1 and event.get("proof_id") != declared.get("proof_id"):
                return self._conflicting_request(event, declared)
            return declared
        return event

    def _conflicting_request(
        self, event: dict[str, Any], declared: dict[str, Any]
    ) -> dict[str, Any]:
        # A changed worker alone must not move a write into a neighbour's
        # open attempt. Require both the writer's event ID and the attempt
        # to agree before overriding the declared grouping.
        event_id, seq = event.get("event_id"), event.get("seq")
        if not isinstance(event_id, str) or type(seq) is not int or seq <= 0:
            return declared
        worker, _, number = event_id.rpartition(":")
        origin = self.active.get(worker)
        if (
            origin is not None
            and number == str(seq)
            and event.get("proof_id")
            and event["proof_id"] == origin.get("proof_id")
            and event.get("attempt_id")
            and event["attempt_id"] == origin.get("attempt_id")
        ):
            return origin
        return declared


def _case_key(event: dict[str, Any]) -> AttemptKey:
    return attempt_coordinates(event) or str(event.get("nodeid") or event.get("test") or "")


def _fallback_name(key: AttemptKey) -> str:
    return key if isinstance(key, str) else "|".join(key)


def _display_name(nodeid: str) -> str:
    return nodeid.rsplit("::", 1)[-1] if "::" in nodeid else nodeid


_Selection = tuple[str, str, str, str]


def _selection(
    event: dict[str, Any], declared: dict[_Selection, dict[str, Any]] | None = None
) -> _Selection | None:
    key = (
        str(event.get("project_id") or ""),
        str(event.get("case_id") or ""),
        str(event.get("variant_id") or ""),
        str(event.get("nodeid") or event.get("test") or ""),
    )
    if not all(key):
        return None
    # A standalone plan may supply the collected project while the writer
    # retains an unconfigured run envelope. Match only that same declaration,
    # without changing the project's value on any event.
    if key[0] == UNKNOWN_PROJECT_ID and declared and isinstance(plan := event.get("plan"), dict):
        project = plan.get("project_id")
        digest = event.get("plan_digest")
        if (
            isinstance(project, str)
            and project
            and project != "legacy"
            and digest
            and digest == plan.get("digest")
        ):
            candidate = project, key[1], key[2], key[3]
            row = declared.get(candidate)
            if row and row.get("plan_digest") == digest and row.get("plan") == plan:
                return candidate
    return key


_SHARED_MODES = ("load", "loadgroup", "loadfile", "loadscope", "worksteal")


class _SharedCollection:
    """Workers sharing a queue collect the same ordered items, then split execution."""

    def __init__(self) -> None:
        self.mode: str | None = None
        self.total: int | None = None
        self.owners: set[str] = set()
        self.starts: set[str] = set()
        self.crashed: set[str] = set()
        self.reference: list[_Selection] | None = None
        self.unmarked = False

    def record_mode(self, event: dict[str, Any], history: _AttemptHistory) -> None:
        mode = event.get("xdist_dist")
        if mode not in _SHARED_MODES:
            return
        if self.mode is not None and mode != self.mode:
            history.error("load_mode", "conflicting shared xdist modes")
        self.mode = mode
        owner = event.get("worker")
        if event["kind"] == "run.start" and isinstance(owner, str) and owner != "controller":
            self.starts.add(owner)

    def collect(
        self, event: dict[str, Any], ordered: list[_Selection], history: _AttemptHistory
    ) -> bool:
        """Return whether these exact obligations are already in the shared counter."""
        if event.get("xdist_dist") not in _SHARED_MODES:
            self.unmarked = True
            return False
        self.record_mode(event, history)
        owner = event.get("worker")
        if (
            not isinstance(owner, str)
            or not owner.strip()
            or owner == "controller"
            or owner in self.owners
        ):
            history.error("load_worker", "missing or duplicate shared worker identity")
        else:
            self.owners.add(owner)
        total = event.get("xdist_workers")
        if type(total) is not int or total < 1 or (self.total is not None and total != self.total):
            history.error("load_count", "invalid or conflicting shared worker count")
        else:
            self.total = total
        cases = event.get("cases")
        names = event.get("nodeids")
        if (
            not is_count(event.get("selected"), len(ordered))
            or not isinstance(cases, (list, tuple))
            or len(cases) != len(ordered)
            or not isinstance(names, (list, tuple))
            or len(names) != len(ordered)
            or any(item[3] != name for item, name in zip(ordered, names, strict=True))
        ):
            history.error("load_selection", "incomplete or misaligned shared worker selection")
        if self.reference is None:
            self.reference = ordered
            return False
        if self.reference != ordered:
            history.error("load_inventory", "shared workers disagree on ordered case identities")
            return False
        return True

    def check_workers(self, history: _AttemptHistory) -> None:
        if self.unmarked:
            history.error("load_mode", "shared xdist collection missing its distribution mode")
        # A replacement collects a full copy. Only a recorded crash of an
        # actual collector can account for an extra inventory.
        if (
            self.total is None
            or len(self.owners) < self.total
            or len(self.owners - self.crashed) > self.total
            or self.starts - self.owners - self.crashed
        ):
            history.error("load_workers", "shared worker inventories do not match worker coverage")


class _AttemptHistory:
    """Each pytest worker runs a whole retry chain before taking its next item."""

    def __init__(self, declared: dict[_Selection, dict[str, Any]]) -> None:
        self.declared = declared
        self.active: dict[str, tuple[_Selection, str, str]] = {}
        self.pending: dict[str, tuple[_Selection, int, bool]] = {}
        self.interrupted: list[tuple[str, _Selection]] = []
        self.errors: list[dict[str, Any]] = []

    def error(self, code: str, reason: str) -> None:
        self.errors.append({"integrity_code": code, "error": reason})

    def record(self, event: dict[str, Any], duplicate: bool) -> None:
        worker = str(event.get("worker") or "")
        attempt = str(event.get("attempt_id") or "")
        # Direct writers and imported ledgers may use their own attempt protocol.
        if (
            event.get("synthetic")
            or event.get("source_schema")
            or not attempt.startswith(("attempt-controller-", "attempt-gw", f"attempt-{worker}-"))
        ):
            return
        item = _selection(event, self.declared)
        proof = str(event.get("proof_id") or "")
        # Handwritten historical runs can have no proof on either boundary.
        # A collected pytest case must supply it, and a mismatch always fails.
        if (
            not item
            or not worker
            or (not proof and item in self.declared)
            or not attempt.startswith(f"attempt-{worker}-")
        ):
            self.error("invalid_attempt", "invalid pytest attempt identity")
            return
        if duplicate:
            self.error("duplicate_attempt", "duplicate pytest attempt boundary")
        identity = item, attempt, proof
        if event["kind"] == "test.start":
            if worker in self.active:
                self.error("overlapping_attempt", "pytest worker already has an open attempt")
                # The open attempt will be counted by its synthetic abort.
                # Count a pending chain separately only if it represents
                # a different selection on this worker.
                pending = self.pending.pop(worker, None)
                if pending is not None:
                    self.error("incomplete_retry", "pytest retry interrupted by an open attempt")
                    previous, _, started = pending
                    if started and self.active[worker][0] != previous:
                        self.interrupted.append((worker, previous))
            self.active[worker] = identity
            return
        paired = self.active.pop(worker, None) == identity
        if not paired:
            self.error("unpaired_attempt", "pytest outcome does not match its start")
        previous, count, started = self.pending.pop(worker, (item, 0, False))
        if previous != item:
            self.error("incomplete_retry", "pytest worker changed selection during a retry")
            # Keep one started selection per chain. Its retry count cannot
            # validate the next test, even when both display names match.
            if started:
                self.interrupted.append((worker, previous))
            count, started = 0, False
        retries = event.get("retries", 0)
        if event.get("rerun") is True:
            if event.get("status") not in {"failed", "broken"}:
                self.error("invalid_retry", "only a failed or broken attempt can be repeated")
            self.pending[worker] = item, count + 1, started or (paired and not duplicate)
        elif type(retries) is not int or retries != count:
            self.error("retry_count", "pytest retry count differs from recorded attempts")


def _reassign_each(
    events: list[dict[str, Any]],
    transfers: list[dict[str, Any]],
    replacements: set[str],
    required: dict[str, Counter[_Selection]],
    history: _AttemptHistory,
) -> dict[str, Counter[_Selection]] | None:
    """Split declared obligations only after validating the entire controller chain."""
    if len(replacements) != len(transfers) or not transfers:
        return None
    controllers = [
        e for e in events if e.get("kind") == "run.start" and e.get("worker") == "controller"
    ]
    if len(controllers) != 1 or controllers[0].get("xdist_dist") != "each":
        return None
    run_id = controllers[0].get("run_id")
    if not isinstance(run_id, str) or not run_id:
        return None

    inventories: dict[str, dict[str, Any]] = {}
    crashes: dict[str, int] = {}
    seen: set[int] = set()
    open_attempts: dict[str, dict[str, Any]] = {}
    for event in events:
        kind = event.get("kind")
        if kind in ("test.start", "test.end"):
            owner = str(event.get("worker") or "")
            attempt = history.active.get(owner)
            if attempt is not None and event.get("attempt_id") == attempt[1]:
                if kind == "test.start":
                    open_attempts[owner] = event
                elif not event.get("synthetic") or event.get("status") != "aborted":
                    return None
            continue
        if kind not in ("collection.end", "worker.crash", "worker.handoff"):
            continue
        if event.get("run_id") != run_id or event.get("synthetic") or event.get("source_schema"):
            return None
        if kind == "collection.end":
            inventories[event["worker"]] = event
            continue
        source = event.get("crashed_worker")
        seq = event.get("seq")
        if (
            event.get("worker") != "controller"
            or type(seq) is not int
            or seq < 1
            or seq in seen
            or event.get("event_id") != f"controller:{seq}"
            or not isinstance(source, str)
            or source not in required
        ):
            return None
        seen.add(seq)
        if kind == "worker.crash":
            if source in crashes:
                return None
            crashes[source] = seq

    result = required.copy()
    # Only the controller's own sequence orders transfers, never worker clocks.
    assigned = {worker: (0, 0) for worker in required if worker not in replacements}
    remaining = set(replacements)
    for receipt in sorted(transfers, key=lambda e: e["seq"]):
        source = receipt["crashed_worker"]
        target = receipt.get("replacement_worker")
        first = receipt.get("first_index")
        count = receipt.get("selected")
        if (
            source not in assigned
            or not isinstance(target, str)
            or target not in remaining
            or type(first) is not int
            or type(count) is not int
        ):
            return None
        begin, since = assigned[source]
        if not (since < crashes.get(source, 0) < receipt["seq"] and begin < first < count):
            return None
        original = inventories[source]
        clone = inventories[target]
        cases = original.get("cases") or ()
        if (
            count != len(cases)
            or count != original.get("selected")
            or count != clone.get("selected")
            or cases != clone.get("cases")
            or original.get("nodeids") != clone.get("nodeids")
            or any(not isinstance(row, dict) for row in cases)
        ):
            return None
        rows: list[_Selection] = []
        for row in cases:
            item = _selection(row)
            if item is None:
                return None
            rows.append(item)
        if list(original.get("nodeids") or ()) != [item[3] for item in rows]:
            return None
        active = history.active.get(source)
        start = open_attempts.get(source)
        if (
            active is None
            or active[0] != rows[first - 1]
            or not start
            or start.get("run_id") != run_id
            or invalid_pytest_proof(start, run_id, collected=True)
        ):
            return None
        # The interrupted item stays on the source. Never move an outcome,
        # proof or retry, even for equal variants with redacted node names.
        result[source] = Counter(rows[begin:first])
        result[target] = Counter(rows[first:])
        del assigned[source]
        assigned[target] = first, receipt["seq"]
        remaining.remove(target)
        # A clone cannot crash before it receives the queue.
        if target in crashes and crashes[target] <= receipt["seq"]:
            return None
    return result


def _logical_run_status(run_ends: list[dict[str, Any]], statuses: Iterable[str]) -> str:
    recorded = max(
        (str(event.get("run_status") or "unknown") for event in run_ends),
        key=lambda status: _RUN_STATUS_PRIORITY.get(status, _RUN_STATUS_PRIORITY["unknown"]),
        default="unknown",
    )
    statuses = set(statuses)
    if {"failed", "broken"} & statuses and _RUN_STATUS_PRIORITY.get(recorded, 6) < 2:
        return "failed"
    if {"aborted", "not_run"} & statuses and recorded == "passed":
        return "incomplete"
    return recorded


def reconcile_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize statuses, synthesize missing terminals, and keep one run end.

    Raw JSONL stays append-only.  This is the common read projection consumed by
    reports, metrics, exporters and the correctness corpus.
    """
    return reconcile_with_ends(events)[0]


def reconcile_with_ends(
    events: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return the logical run and the unmerged run ends in input order.

    Preserve duplicate and missing shard boundaries for timing checks. A
    synthesized logical end is never evidence that a worker finished.
    """
    return _reconcile(events, copy_events=True)


def _reconcile(
    events: list[dict[str, Any]],
    *,
    copy_events: bool,
    observe: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Only exclusive owners of fresh decoded or redacted rows may normalize in place."""
    if not events:
        return [], []

    normalized: list[dict[str, Any]] = []
    run_ends: list[dict[str, Any]] = []
    selected: dict[str, str] = {}
    selected_details: dict[str, dict[str, Any]] = {}
    # The empty scope is shared by serial, historical and load-balanced runs.
    required: dict[str, Counter[_Selection]] = {}
    each_counts: list[int] = []
    replacements: set[str] = set()
    transfers: list[dict[str, Any]] = []
    each = False
    shared_mode = False
    shared = _SharedCollection()
    details: dict[_Selection, dict[str, Any]] = {}
    history = _AttemptHistory(details)
    request_owner = RequestOwners().owner
    attempt_events: dict[AttemptKey, list[dict[str, Any]]] = defaultdict(list)
    started: dict[AttemptKey, dict[str, Any]] = {}
    terminal: dict[AttemptKey, dict[str, Any]] = {}
    crash_errors: dict[str, list[str]] = defaultdict(list)
    damage: list[dict[str, Any]] = []
    aliases: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    packs: dict[str, list[tuple[AttemptKey, dict[str, Any]]]] = defaultdict(list)

    for source in events:
        if observe is not None:
            observe(source)
        event = dict(source) if copy_events else source
        kind = event.get("kind")
        if kind == "run.end":
            if any(
                k in event and not is_count(event[k])
                for k in ("collection_errors", "deselected", "reruns")
            ):
                history.error("invalid_run_counts", "invalid collection or rerun count")
            run_ends.append(event)
            continue
        if kind == "run.start" and event.get("xdist_dist"):
            if event["xdist_dist"] == "each":
                each = True
            else:
                shared_mode = True
                shared.record_mode(event, history)
        if kind == "collection.end":
            ordered: list[_Selection] = []
            if any(
                k in event and not is_count(event[k]) for k in ("selected", "errors", "deselected")
            ):
                history.error("invalid_collection_counts", "invalid collection count")
            names = event.get("nodeids", [])
            if not isinstance(names, (list, tuple)):
                history.error("invalid_collection_nodeids", "invalid collection node list")
                names = []
            bad_name = False
            for name in names:
                if not isinstance(name, str) or not name.strip():
                    bad_name = True
                    continue
                if name not in selected:
                    selected[name] = _display_name(name)
            if bad_name:
                history.error("invalid_collection_nodeids", "invalid collection node ID")
            cases = event.get("cases", [])
            if not isinstance(cases, (list, tuple)):
                history.error("invalid_collection_cases", "invalid collection case list")
                cases = []
            bad_case_name = False
            shared_queue = event.get("xdist_dist") in _SHARED_MODES
            invalid_identity = False
            for case in cases:
                if not isinstance(case, dict) or "nodeid" not in case:
                    continue
                locator = case["nodeid"]
                if not isinstance(locator, str) or not locator.strip():
                    bad_case_name = True
                    continue
                selected[locator] = str(case.get("display_name") or _display_name(locator))
                # The node ID above is already validated. In a shared queue
                # compare typed IDs before any legacy conversion to text.
                item: _Selection | None
                if shared_queue:
                    project, cid, variant = (
                        case.get("project_id"),
                        case.get("case_id"),
                        case.get("variant_id"),
                    )
                    if (
                        isinstance(project, str)
                        and project.strip()
                        and isinstance(cid, str)
                        and cid.strip()
                        and isinstance(variant, str)
                        and variant.strip()
                    ):
                        item = project, cid, variant, locator
                    else:
                        invalid_identity = True
                        item = _selection(case)
                else:
                    item = _selection(case)
                if item:
                    ordered.append(item)
                    details[item] = case
                else:
                    selected_details[locator] = case
            if bad_case_name:
                history.error("invalid_collection_cases", "invalid collection case node ID")
            if invalid_identity:
                history.error("load_identity", "invalid shared selection identity")
            if event.get("xdist_dist") == "each":
                inventory = Counter(ordered)
                each = True
                owner = event.get("worker")
                total = event.get("xdist_workers")
                if (
                    not isinstance(owner, str)
                    or not owner
                    or owner == "controller"
                    or owner in required
                ):
                    history.error("each_worker", "missing or duplicate xdist each worker identity")
                else:
                    required[owner] = inventory
                    if event.get("each_replacement") is True:
                        replacements.add(owner)
                if type(total) is not int or total < 1:
                    history.error("each_count", "invalid xdist each worker count")
                else:
                    each_counts.append(total)
                if sum(inventory.values()) != event.get("selected") or len(names) != event.get(
                    "selected"
                ):
                    history.error("each_selection", "incomplete xdist each worker selection")
            elif not shared.collect(event, ordered, history):
                # Preserve all obligations even on disagreement. Matching
                # copies need neither a second counter nor a union.
                if "" not in required:
                    required[""] = Counter(ordered)
                else:
                    required[""] |= Counter(ordered)
        if kind == "worker.crash":
            # The reporter is normally the controller. Only the named worker
            # can explain an open attempt, even if it has since been replaced.
            crashed = event.get("crashed_worker")
            if isinstance(crashed, str) and crashed:
                crash_errors[crashed].append(str(event.get("error") or "worker crashed"))
                if event.get("worker") == "controller":
                    shared.crashed.add(crashed)
        elif kind == "worker.handoff":
            transfers.append(event)
        if kind == "ledger.damage":
            damage.append(event)
        key: AttemptKey = ""
        if kind == "test.start":
            key = _case_key(event)
            if key:
                raw_test = str(event.get("test") or _fallback_name(key))
                locator = str(event.get("nodeid") or raw_test)
                aliases[raw_test][str(event.get("worker") or "")] = event
                event.setdefault("nodeid", locator)
                if "display_name" not in event:
                    event["display_name"] = _display_name(locator)
                history.record(event, key in started)
                started[key] = event
                selected.setdefault(locator, str(event["display_name"]))
        elif event.get("test") and kind != "api.request":
            # Shards may interleave two identical short names. Resolve modern
            # rows by attempt, even if a different worker started more recently.
            # Imported /1 coordinates can be derived from the short name alone.
            coordinates = attempt_coordinates(event)
            imported = event.get("source_schema") == "testence/1" and (
                not coordinates or (coordinates[0] == "legacy" and coordinates[3] == "legacy-1")
            )
            if coordinates and not imported:
                key = coordinates
                start = started.get(key) if "nodeid" not in event else None
            else:
                choices = aliases.get(str(event["test"]))
                start = None
                if choices:
                    owner = str(event.get("worker") or "")
                    if owner:
                        start = choices.get(owner)
                    elif len(choices) == 1:
                        start = next(iter(choices.values()))
                    if start and event.get("nodeid") and event["nodeid"] != start["nodeid"]:
                        start = None
                    if imported and start is None:
                        history.error("ambiguous_alias", "imported test name has no unique owner")
            if start is not None:
                if imported:
                    for field in (
                        "project_id",
                        "case_id",
                        "variant_id",
                        "attempt_id",
                        "proof_id",
                        "parameters",
                    ):
                        if field in start:
                            event[field] = start[field]
                event.setdefault("nodeid", start["nodeid"] or str(event["test"]))
            if kind in {"test.phase", "test.end"}:
                key = key or _case_key(event)
                if key:
                    if "nodeid" not in event:
                        event["nodeid"] = _fallback_name(key)
                    locator = str(event.get("nodeid") or event["test"])
                    if "display_name" not in event:
                        event["display_name"] = selected.get(locator) or _display_name(locator)
                if kind == "test.end":
                    event["status"] = normalize_execution_status(event.get("status"))
                    history.record(event, key in terminal)
                    terminal[key] = event
        # A request's declared identity is evidence, never repair it from an alias.
        binding = request_owner(event)
        if binding.get("test"):
            key = key or _case_key(binding)
            attempt_events[key].append(event)
            if kind in ("pack", "test.end"):
                path = event.get("dir" if kind == "pack" else "pack")
                if isinstance(path, str) and path:
                    name = os.path.normcase(os.path.normpath(path.replace("\\", "/")))
                    packs[name].append((key, event))
        normalized.append(event)

    if shared.mode and not each:
        shared.check_workers(history)
    worker_count = len(required)
    if transfers or replacements:
        # A missing original worker must not be hidden by a clone's inventory.
        original_count = len(required) - len(replacements)
        split = None
        if (
            each
            and not shared_mode
            and "" not in required
            and not damage
            and not history.errors
            and each_counts
            and all(total == original_count for total in each_counts)
        ):
            split = _reassign_each(normalized, transfers, replacements, required, history)
        if split is None:
            history.error("each_handoff", "unconfirmed xdist each queue transfer")
        else:
            required = split
            worker_count = original_count
    if each:
        if shared_mode or "" in required:
            history.error("each_mode", "inconsistent xdist each distribution mode")
        if not each_counts or any(total != worker_count for total in each_counts):
            history.error(
                "each_count", "xdist each worker inventories do not match the worker count"
            )

    template = next((event for event in normalized if event.get("kind") == "run.start"), events[0])
    run_id = str(template.get("run_id") or template.get("run") or "")
    version = template.get("v")
    last_seq = 0
    last_ts = ""

    def next_sequence() -> int:
        nonlocal last_seq, last_ts
        if not last_seq:
            last_seq = max((int(event.get("seq") or 0) for event in events), default=0)
            last_ts = max((str(event.get("ts") or "") for event in events), default="")
        last_seq += 1
        return last_seq

    missing_attempts: Counter[tuple[str, str, str]] = Counter()

    def synthetic(
        nodeid: str,
        status: str,
        reason: str,
        identity: dict[str, Any] | None = None,
        worker: str = "",
    ) -> dict[str, Any]:
        seq = next_sequence()
        identity = identity or {}
        case_id = str(identity.get("case_id") or nodeid)
        variant_id = str(identity.get("variant_id") or "default")
        project_id = str(identity.get("project_id") or template.get("project_id") or "legacy")
        attempt_id = str(identity.get("attempt_id") or "")
        if not attempt_id:
            logical = project_id, case_id, variant_id
            missing_attempts[logical] += 1
            attempt_id = f"attempt-not-started-{missing_attempts[logical]}"
        parameters = identity.get("parameters")
        event: dict[str, Any] = {
            "v": version,
            "run": run_id,
            "run_id": run_id,
            "project_id": project_id,
            "case_id": case_id,
            "variant_id": variant_id,
            "attempt_id": attempt_id,
            "proof_id": str(identity.get("proof_id") or "unknown"),
            "parameters": dict(parameters) if isinstance(parameters, dict) else {},
            "event_id": f"reconcile:{seq}",
            "seq": seq,
            "ts": last_ts,
            "kind": "test.end",
            "test": nodeid,
            "nodeid": nodeid,
            "display_name": identity.get("display_name")
            or selected.get(nodeid, _display_name(nodeid)),
            "status": status,
            "phase": "unknown",
            "duration_ms": 0.0,
            "error": reason,
            "synthetic": True,
        }
        if worker:
            event["worker"] = worker
        case_key = _case_key(event)
        terminal[case_key] = event
        attempt_events[case_key].append(event)
        return event

    # Full inventories are reconciled by selection below. Only legacy names
    # can need an additional scan of the attempt boundaries. Keep input order.
    unresolved = dict.fromkeys(selected)
    for item in details:
        unresolved.pop(item[3], None)
    if unresolved:
        for boundary in chain(started.values(), terminal.values()):
            unresolved.pop(str(boundary.get("nodeid") or boundary.get("test") or ""), None)
            if not unresolved:
                break
    for nodeid in unresolved:
        normalized.append(
            synthetic(
                nodeid,
                "not_run",
                "selected test was not started",
                selected_details.get(nodeid),
            )
        )

    # A legacy truncated ledger may have no collection inventory.
    for case_key, start_event in started.items():
        if case_key not in terminal:
            nodeid = str(
                start_event.get("nodeid") or start_event.get("test") or _fallback_name(case_key)
            )
            selected.setdefault(
                nodeid, str(start_event.get("display_name") or _display_name(nodeid))
            )
            owner_id = start_event.get("worker")
            worker = owner_id if isinstance(owner_id, str) else ""
            reason = "; ".join(crash_errors.get(worker, ()))
            normalized.append(
                synthetic(
                    nodeid,
                    "aborted",
                    reason or "test started but no terminal event was recorded",
                    start_event,
                    worker=worker,
                )
            )

    observed: dict[str, Counter[_Selection]] = defaultdict(Counter)
    unknown_owner = False
    for event in terminal.values():
        if shared.mode and not each and not event.get("synthetic"):
            owner_id = event.get("worker")
            if not isinstance(owner_id, str) or owner_id not in shared.owners:
                unknown_owner = True
        if event.get("rerun") is not True and (item := _selection(event, details)):
            scope = str(event.get("worker") or "") if each else ""
            observed[scope][item] += 1
    for worker, interrupted in history.interrupted:
        observed[worker if each else ""][interrupted] += 1
    for worker, (pending_item, _, was_started) in history.pending.items():
        history.error("incomplete_retry", "pytest retry has no final outcome")
        # An interrupted retry already contributed its synthetic aborted end.
        if was_started and (
            worker not in history.active or history.active[worker][0] != pending_item
        ):
            observed[worker if each else ""][pending_item] += 1
    if each and any(
        scope not in required or not counts <= required[scope] for scope, counts in observed.items()
    ):
        history.error("each_unexpected", "unexpected outcome in xdist each worker selection")
    if shared.mode and not each:
        if unknown_owner:
            history.error("load_owner", "outcome without a shared worker collection")
        if "" in required and any(n > required[""][item] for item, n in observed[""].items()):
            history.error("load_unexpected", "unexpected outcome in shared xdist selection")
    for scope, expected in required.items():
        for missing in (expected - observed[scope]).elements():
            normalized.append(
                synthetic(
                    missing[3],
                    "not_run",
                    "selected test was not started",
                    details[missing],
                    worker=scope,
                )
            )

    for case_key, terminal_event in terminal.items():
        verdict = evaluate_attempt(attempt_events.get(case_key, []), terminal_event)
        start = started.get(case_key)
        if start is not None and invalid_pytest_proof(start, run_id, collected=bool(details)):
            history.error("pytest_proof", PYTEST_PROOF_ERROR)
            # Execution and local observations are retained. Nothing from a
            # different proof can satisfy this attempt's required assertions.
            if terminal_event.get("status") not in {"aborted", "not_run", "skipped"}:
                verdict["assurance"] = "unverified"
            verdict["assurance_reasons"].append(PYTEST_PROOF_ERROR)
            verdict["observed_required_assertions"] = 0
        terminal_event.update(verdict)
    # Older writers reused the same folder on retries. Even the last manifest
    # may include files left by a previous attempt. Keep the outcomes and
    # worker handoff accounting, but never offer the files to either proof.
    for references in packs.values():
        owners = {(key, str(row.get("worker") or "controller")) for key, row in references}
        if len(owners) < 2:
            continue
        history.error("shared_pack", "different attempts reference the same evidence pack")
        for _, record in references:
            record.pop("dir" if record["kind"] == "pack" else "pack", None)
            record["pack_unavailable"] = "shared_pack"
    damage.extend(history.errors)

    if run_ends:
        final_event: dict[str, Any] = max(
            run_ends,
            key=lambda event: _RUN_STATUS_PRIORITY.get(
                str(event.get("run_status") or "unknown"), _RUN_STATUS_PRIORITY["unknown"]
            ),
        )
        final = dict(final_event)
        # A worker can finish first or supply the worst status. Only the
        # controller measures the entire xdist session, including its tail.
        if any(end.get("worker") not in (None, "", "controller") for end in run_ends):
            controllers = [end for end in run_ends if end.get("worker") == "controller"]
            if len(controllers) == 1:
                # Keep the worst outcome (including its error and exit code),
                # but use the controller's boundary. Otherwise a second read
                # sees a lone worker end and discards the session duration.
                controller = controllers[0]
                for field in ("worker", "event_id", "seq", "ts", "duration_ms"):
                    if field in controller:
                        final[field] = controller[field]
                    else:
                        final.pop(field, None)
            else:
                final.pop("duration_ms", None)
    else:
        seq = next_sequence()
        final = {
            "v": version,
            "run": run_id,
            "run_id": run_id,
            "project_id": str(template.get("project_id") or "legacy"),
            "event_id": f"reconcile:{seq}",
            "seq": seq,
            "ts": last_ts,
            "kind": "run.end",
            "exit_code": -1,
            "synthetic": True,
            "error": "run has no terminal event",
        }
    counts = {
        status: 0 for status in ("passed", "failed", "broken", "skipped", "aborted", "not_run")
    }
    reruns = 0
    for event in terminal.values():
        # An attempt that was repeated is evidence, not an outcome: the
        # test's outcome is its last attempt, as pytest's own exit status says.
        if event.get("rerun") is True:
            reruns += 1
            continue
        counts[normalize_execution_status(event.get("status"))] += 1
    final.update(counts)
    final["reruns"] = reruns
    status_values = (status for status, count in counts.items() if count)
    final["run_status"] = _logical_run_status(run_ends, status_values)
    # A missing run.end must never become a successful logical run.
    if not run_ends:
        final["run_status"] = "incomplete"
    if damage:
        final["run_status"] = "incomplete"
        final["integrity_errors"] = [
            {
                "code": str(event.get("integrity_code") or "unknown"),
                "error": str(event.get("error") or "ledger integrity failure"),
                **({"path": event["path"]} if event.get("path") else {}),
            }
            for event in damage
        ]
    normalized.append(final)
    return normalized, run_ends
