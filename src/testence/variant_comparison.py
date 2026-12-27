"""Directional execution diagnostics for complete single-attempt pytest runs."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from operator import itemgetter
from pathlib import Path
from typing import Any, NamedTuple

from . import comparison
from .comparison import ComparisonError as ComparisonError
from .evidence.events import is_count
from .evidence.reader import order_run_events, read_pytest_shards
from .evidence.reconcile import _reconcile, reconcile_events
from .evidence.sanitize import _clip
from .identity import EVIDENCE_SCHEMA, UNKNOWN_PROJECT_ID

Doc = dict[str, Any]
_WORKER = re.compile(r"controller|gw(?:0|[1-9][0-9]{0,5})")
_END_FIELDS = ("collection_errors", "deselected", "reruns", "exit_code", "run_status")
_COLLECTION_FIELDS = ("cases", "selected", "errors", "deselected", "nodeids")


class _Key(NamedTuple):
    scope: str
    case: str
    nodeid: str
    variant: str


class _Inventory(NamedTuple):
    project: str
    each: bool
    outcomes: dict[_Key, Doc]


def _masked(value: str) -> bool:
    return "<redacted>" in value or "<truncated:" in value


def _key(row: Doc, project: str, scope: str) -> _Key:
    case, nodeid, variant = row["case_id"], row["nodeid"], row["variant_id"]
    if (
        row["project_id"] != project
        or not all(isinstance(s, str) and s.strip() for s in (case, nodeid, variant))
        or _masked(case)
        or _masked(variant)
        or "<truncated:" in nodeid
    ):
        raise ComparisonError("incomplete or ambiguous identity")
    return _Key(scope, case, nodeid, variant)


def _missing_fields(event: Doc, fields: tuple[str, ...]) -> str:
    # Only emit names from the reader's schema, never keys supplied by a ledger.
    return ", ".join(field for field in fields if field not in event)


def _selection(event: Doc, project: str, mode: str | None, workers: int) -> list[_Key]:
    if missing := _missing_fields(event, _COLLECTION_FIELDS):
        raise ComparisonError(f"{event['worker']} collection.end missing fields: {missing}")
    cases = event["cases"]
    if (
        not isinstance(cases, list)
        or not cases
        or not is_count(event["selected"], len(cases))
        or not is_count(event["errors"], 0)
        or not is_count(event["deselected"], 0)
        or event.get("xdist_dist") != mode
        or type(event.get("xdist_workers", 0)) is not int
        or event.get("xdist_workers", 0) != workers
    ):
        raise ComparisonError("invalid or partial collection")
    keys = [_key(row, project, "") for row in cases]
    if len(set(keys)) != len(keys) or event["nodeids"] != [key.nodeid for key in keys]:
        raise ComparisonError("ambiguous collection or mismatched node IDs")
    return keys


def _inventory(events: list[Doc]) -> _Inventory:
    return _validated(events)[0]


def _worker_local_merge(ordered: list[Doc]) -> bool:
    """Can this time merge only interleave independent worker histories?"""
    last: dict[str, int] = {}
    inventory = None
    for event in ordered:
        worker = event["worker"]
        seq = event["seq"]
        if seq != last.get(worker, 0) + 1:
            return False
        last[worker] = seq
        if event["kind"] == "worker.handoff" or event.get("integrity_errors"):
            return False
        if event["kind"] == "collection.end":
            # Selection keys have already passed the physical checks. Also
            # exclude conflicting metadata whose last writer could change.
            if inventory is not None and inventory != event["cases"]:
                return False
            inventory = event["cases"]
        if event.get("test"):
            attempt = event.get("attempt_id")
            if (
                not isinstance(attempt, str)
                or not attempt.startswith(f"attempt-{worker}-")
                or not event.get("case_id")
                or not event.get("variant_id")
            ):
                return False
    return True


def _validated(events: list[Doc], *, chronological: bool = False) -> tuple[_Inventory, list[Doc]]:
    """Consume freshly decoded events. Always check physical order before sorting."""
    project, run_id = events[0]["project_id"], events[0]["run_id"]
    if (
        not isinstance(project, str)
        or not project.strip()
        or project == UNKNOWN_PROJECT_ID
        or _masked(project)
        or not isinstance(run_id, str)
        or not run_id.strip()
    ):
        raise ComparisonError("requires a configured project and run ID")
    shards: dict[str, list[Doc]] = defaultdict(list)
    typed_order = chronological
    for event in events:
        worker, seq, kind = event["worker"], event["seq"], event["kind"]
        if kind in {
            "collection.error",
            "collection.skip",
            "collection.deselected",
            "testplan.unresolved",
        }:
            raise ComparisonError("incomplete collection or unresolved test plan")
        shard = shards[worker]
        if (
            (not shard and not _WORKER.fullmatch(worker))
            or type(seq) is not int
            or seq != len(shard) + 1
            or event["event_id"] != f"{worker}:{seq}"
            or event["v"] != EVIDENCE_SCHEMA
            or "source_schema" in event
            or event["run_id"] != run_id
            or event["project_id"] != project
            or not isinstance(kind, str)
            or not kind
            or kind in {"ledger.damage", "worker.crash"}
            or event.get("synthetic")
            or event.get("rerun")
        ):
            raise ComparisonError("damaged, synthetic or repeated execution")
        shard.append(event)
        if typed_order and type(event.get("ts")) is not str:
            typed_order = False

    mode = shards["controller"][0].get("xdist_dist")
    workers = len(shards) - 1
    if mode not in (
        {"load", "loadscope", "loadfile", "loadgroup", "worksteal", "each"} if workers else {None}
    ):
        raise ComparisonError("invalid worker layout")
    each = mode == "each"
    outcomes: dict[_Key, Doc] = {}
    selected: set[_Key] = set()
    reference: list[_Key] = []
    for worker, shard in shards.items():
        first, last = shard[0], shard[-1]
        if last["kind"] == "run.end" and (missing := _missing_fields(last, _END_FIELDS)):
            # Older archives can lack both summaries. Inspect the collection
            # only on this error path so one diagnostic explains both gaps.
            message = f"{worker} run.end missing fields: {missing}"
            collection = next((e for e in shard if e["kind"] == "collection.end"), None)
            if collection and (missing := _missing_fields(collection, _COLLECTION_FIELDS)):
                message += f" / collection.end missing fields: {missing}"
            raise ComparisonError(message)
        if (
            first["kind"] != "run.start"
            or first.get("control") is not None
            or first.get("xdist_dist") != mode
            or last["kind"] != "run.end"
            or not is_count(last["collection_errors"], 0)
            or not is_count(last["deselected"], 0)
            or not is_count(last["reruns"], 0)
            or type(last["exit_code"]) is not int
            or last["exit_code"] not in (0, 1)
            or last["run_status"] != ("failed" if last["exit_code"] else "passed")
        ):
            raise ComparisonError("incomplete worker or unsupported exit")
        executor = worker != "controller" or not workers
        scope = worker if each else ""
        collected = False
        for e in shard[1:-1]:
            kind = e["kind"]
            if kind in {"run.start", "run.end"}:
                raise ComparisonError("duplicate run boundary")
            if kind == "collection.end":
                if collected or not executor:
                    raise ComparisonError("unexpected collection")
                keys = _selection(e, project, mode, workers)
                if reference and reference != keys:
                    raise ComparisonError("workers disagree on selection")
                reference = keys
                selected.update((k._replace(scope=scope) for k in keys) if each else keys)
                collected = True
            elif kind in {"test.start", "test.end"}:
                key = _key(e, project, scope)
                if (
                    not collected
                    or key not in selected
                    or e["test"] != _clip(key.nodeid, 500)
                    or not re.fullmatch(rf"attempt-{worker}-[1-9][0-9]*", e["attempt_id"])
                    or not e["proof_id"]
                ):
                    raise ComparisonError("invalid attempt or selection")
                if kind == "test.end":
                    status = e["status"]
                    if key in outcomes or status not in {"passed", "failed", "broken", "skipped"}:
                        raise ComparisonError("duplicate or incomplete outcome")
                    outcomes[key] = {"event_id": e["event_id"], "status": status}
        if executor != collected:
            raise ComparisonError("missing worker collection")
    if selected != outcomes.keys():
        raise ComparisonError("selection and outcomes differ")
    # A pure interleaving leaves each worker's attempt keys, proof events and
    # retry chain together in sequence. Reconcile once in assertion order.
    # Otherwise validate the physical projection first, without changing it.
    ordered = events
    if chronological:
        ordered = events.copy()
        if typed_order:
            # seq is an integer and strictly increasing per shard. On a
            # single shard, stable sorting by time already breaks ties by seq.
            ordered.sort(key=itemgetter("ts", "seq") if workers else itemgetter("ts"))
        else:
            order_run_events(ordered)
    separate = chronological and ordered != events and (each or not _worker_local_merge(ordered))
    if separate:
        normalized = reconcile_events(events)
    else:
        normalized = _reconcile(ordered, copy_events=False)[0]
    final = normalized[-1]
    failed = any(row["status"] in {"failed", "broken"} for row in outcomes.values())
    expected = "failed" if failed else "passed"
    if (
        final.get("integrity_errors")
        or final["run_status"] != expected
        or shards["controller"][-1]["run_status"] != expected
        or final["aborted"]
        or final["not_run"]
        or final["reruns"]
    ):
        raise ComparisonError("inconsistent attempts or final status")
    if separate:
        del normalized
        normalized = _reconcile(ordered, copy_events=False)[0]
    return _Inventory(project, each, outcomes), normalized


@contextmanager
def _checking(side: str) -> Iterator[None]:
    try:
        yield
    except ComparisonError as exc:
        raise ComparisonError(f"{side}: {exc}") from None
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        LookupError,
        OverflowError,
        RecursionError,
    ):
        raise ComparisonError(f"{side}: invalid or unreadable pytest evidence") from None


def _read(path: Path, side: str) -> _Inventory:
    with _checking(side):
        return _inventory(read_pytest_shards(path))


def _read_both(path: Path, side: str) -> tuple[_Inventory, comparison._Replay]:
    with _checking(side):
        inventory, normalized = _validated(read_pytest_shards(path), chronological=True)
        return inventory, comparison._snapshot(normalized)


def compare_all(baseline: Path, current: Path) -> Doc:
    """Require both comparisons to succeed on the same captured bytes per side."""
    old, before = _read_both(baseline, "baseline")
    new, after = _read_both(current, "current")
    variants = _compare_inventories(old, new)
    assertions = comparison._compare_replays(before, after)
    return dict(
        diagnostic_only=True,
        changed=bool(variants["changes"] or assertions["changes"]),
        variants=variants,
        assertions=assertions,
    )


def render_all(delta: Doc) -> str:
    summary = "Review changes." if delta["changed"] else "No changes."
    return "\n\n".join(
        (
            f"Variant and assertion comparison. {summary}",
            render_variants(delta["variants"]),
            comparison.render_comparison(delta["assertions"]),
        )
    )


def compare_variants(baseline: Path, current: Path) -> Doc:
    return _compare_inventories(_read(baseline, "baseline"), _read(current, "current"))


def _compare_inventories(before: _Inventory, after: _Inventory) -> Doc:
    if before.project != after.project or before.each != after.each:
        raise ComparisonError("different projects or incompatible worker scopes")
    old, new = before.outcomes, after.outcomes
    removed = old.keys() - new.keys()
    added = new.keys() - old.keys()
    old_counts = Counter(k[:3] for k in old)
    new_counts = Counter(k[:3] for k in new)
    # A unique, unmasked name can explain a missing identity. It never restores it.
    candidates = {k[:3]: k for k in added if new_counts[k[:3]] == 1 and not _masked(k.nodeid)}
    paired: set[_Key] = set()
    changes: list[Doc] = []
    changed = 0
    for key, row in old.items():
        if key in removed:
            other = candidates.get(key[:3]) if old_counts[key[:3]] == 1 else None
            if other is None:
                changes.append(dict(kind="removed", baseline=row))
            else:
                paired.add(other)
                changes.append(dict(kind="variant_id_changed", baseline=row, current=new[other]))
        elif row["status"] != new[key]["status"]:
            changed += 1
            changes.append(dict(kind="status_changed", baseline=row, current=new[key]))
    changes.extend(
        dict(kind="added", current=row) for k, row in new.items() if k in added and k not in paired
    )
    return dict(
        diagnostic_only=True,
        preserved=not removed and not changed and all(new[k]["status"] == "passed" for k in added),
        baseline=len(old),
        current=len(new),
        current_outcomes=dict(Counter(row["status"] for row in new.values())),
        retained=len(old) - len(removed),
        removed=len(removed),
        added=len(added),
        variant_id_changed=len(paired),
        status_changed=changed,
        changes=changes,
    )


def render_variants(delta: Doc) -> str:
    fields = (
        "baseline",
        "current",
        "retained",
        "removed",
        "added",
        "variant_id_changed",
        "status_changed",
    )
    lines = [
        "Execution diagnostic only. " + ("Preserved." if delta["preserved"] else "Review changes."),
        "  ".join(f"{key}={delta[key]}" for key in fields),
        "Current execution "
        + "  ".join(f"{key}={value}" for key, value in delta["current_outcomes"].items()),
    ]
    for change in delta["changes"]:
        refs = [
            f"{side} {change[side]['event_id']} {change[side]['status']}"
            for side in ("baseline", "current")
            if side in change
        ]
        lines.append(f"{change['kind']} " + " -> ".join(refs))
    return "\n".join(lines)
