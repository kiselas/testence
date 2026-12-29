"""Integrity-aware reader for controller and worker evidence ledgers."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from operator import itemgetter
from pathlib import Path
from typing import Any

from testence import kernels
from testence.assurance import assertion_errors
from testence.contracts.versions import RUN_MANIFEST_SCHEMA
from testence.identity import EVIDENCE_SCHEMA, _adapt_parsed_event

from .events import is_count
from .writer import ledger_paths


class LedgerIntegrityError(ValueError):
    """A ledger cannot be safely interpreted, even as an incomplete run."""


@dataclass(frozen=True)
class IntegrityIssue:
    code: str
    detail: str
    path: str | None = None


@dataclass
class _ShardProof:
    worker: str
    wrong_owner: bool = False
    conflicting_alias: bool = False
    distributed: bool = False
    gap: bool | None = None
    start: bool = False
    end: bool | None = None
    crashed: set[str] = field(default_factory=set)

    def record_crash(self, event: dict[str, Any]) -> None:
        target = event.get("crashed_worker")
        if (
            self.start
            and self.end is None
            and event.get("worker") == "controller"
            and isinstance(target, str)
            and target.strip()
            and not event.get("synthetic")
            and "source_schema" not in event
        ):
            self.crashed.add(target)


@dataclass(frozen=True)
class _Snapshot:
    size: int
    digest: str
    stamp: tuple[int, ...]
    proof: _ShardProof
    completion: dict[str, Any] | None = None
    collection: dict[str, Any] | None = None


def _stamp(path: Path) -> tuple[int, ...]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _parse_complete_prefix(
    path: Path, data: bytes
) -> tuple[list[dict[str, Any]], list[IntegrityIssue]]:
    issues: list[IntegrityIssue] = []
    if not data:
        return [], [IntegrityIssue("empty_ledger", "ledger is empty", path.name)]

    complete = data
    if not data.endswith(b"\n"):
        boundary = data.rfind(b"\n")
        complete = data[: boundary + 1] if boundary >= 0 else b""
        dropped = memoryview(data)[boundary + 1 :]
        issues.append(
            IntegrityIssue(
                "torn_tail",
                f"ignored {len(dropped)} unterminated byte(s) "
                f"(sha256:{hashlib.sha256(dropped).hexdigest()})",
                path.name,
            )
        )
    if not complete:
        return [], issues
    if complete.isspace():
        issues.append(IntegrityIssue("empty_ledger", "ledger has no records", path.name))
        return [], issues
    try:
        parsed = kernels.parse_ledger(complete)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise LedgerIntegrityError(f"{path.name}: corrupt complete JSONL record: {exc}") from exc
    return parsed, issues


def _read_shard(
    path: Path,
    events: list[dict[str, Any]],
    issues: list[IntegrityIssue],
    *,
    serial: bool,
    check_addresses: bool,
) -> _Snapshot:
    stamp = _stamp(path)
    data = path.read_bytes()
    # Bind the full byte sequence (including an ignored tail) to this parse.
    # Reopening after parsing can accidentally authenticate another version.
    size, digest = len(data), hashlib.sha256(data).hexdigest()
    parsed, path_issues = _parse_complete_prefix(path, data)
    if serial and len(parsed) != data.count(b"\n"):
        raise LedgerIntegrityError("serial ledger requires one event per line")
    del data
    issues.extend(path_issues)
    controller = path.name == "run.jsonl"
    worker = "controller" if controller else path.stem[4:]
    proof = _ShardProof(worker, wrong_owner=not controller and worker == "controller")
    completion = collection = None
    gap = False
    for index, document in enumerate(parsed, start=1):
        try:
            event = _adapt_parsed_event(document)
        except (TypeError, ValueError, OverflowError) as exc:
            raise LedgerIntegrityError(f"{path.name}: event {index}: {exc}") from exc
        # Both adapters just populated any missing alias. Compare it while
        # the envelope is hot, before scanning the combined run.
        if event["run"] != event["run_id"]:
            proof.conflicting_alias = True
        if event is not document:
            parsed[index - 1] = event
        # A later file can be the first to declare xdist. Capture the facts
        # now and decide which diagnostics apply once all files are known.
        if check_addresses:
            if event.get("worker") != worker:
                proof.wrong_owner = True
            if not gap and (event.get("seq") != index or event["event_id"] != f"{worker}:{index}"):
                gap = True
        kind = event.get("kind")
        if kind == "run.start":
            proof.distributed |= bool(event.get("xdist_dist"))
            proof.start = index == 1 and not event.get("synthetic") and "source_schema" not in event
        elif kind == "collection.end":
            proof.distributed |= bool(event.get("xdist_dist"))
            if controller:
                collection = event
        elif kind == "run.end":
            proof.end = (
                proof.end is None
                and index == len(parsed)
                and not event.get("synthetic")
                and "source_schema" not in event
            )
            # The manifest checkpoints the last physical controller end.
            if controller:
                completion = event
        elif kind in ("worker.handoff", "worker.crash"):
            if not controller:
                issues.append(
                    IntegrityIssue(
                        "each_handoff", "controller dispatch event in worker ledger", path.name
                    )
                )
            elif kind == "worker.crash":
                proof.record_crash(event)
    events.extend(parsed)
    if check_addresses:
        proof.gap = gap
    elif proof.distributed:
        # A lone controller can still declare xdist (e.g. all workers lost).
        # Avoid formatting per-event addresses for ordinary serial runs.
        proof.wrong_owner = any(e.get("worker") != worker for e in events)
        proof.gap = any(
            e.get("seq") != i or e["event_id"] != f"{worker}:{i}" for i, e in enumerate(events, 1)
        )
    return _Snapshot(size, digest, stamp, proof, completion, collection)


def _shard_issues(snapshots: dict[str, _Snapshot], *, pytest_shards: bool) -> list[IntegrityIssue]:
    """Apply the distribution protocol to all files, including unmarked siblings."""
    distributed = any(s.proof.distributed for s in snapshots.values())
    if not distributed and not pytest_shards:
        return []
    issues = []
    controller = snapshots.get("run.jsonl")
    crashed = controller.proof.crashed if controller else set()
    if distributed and controller is None:
        issues.append(IntegrityIssue("xdist_start", "missing xdist controller ledger"))
    for name, snapshot in snapshots.items():
        proof = snapshot.proof
        if proof.wrong_owner:
            if pytest_shards:
                raise LedgerIntegrityError("worker does not match ledger")
            issues.append(IntegrityIssue("xdist_owner", "worker does not match ledger", name))
        if not distributed:
            continue
        if proof.gap:
            issues.append(
                IntegrityIssue("xdist_sequence", "invalid xdist record sequence or ID", name)
            )
        if not proof.start:
            issues.append(IntegrityIssue("xdist_start", "expected one initial run.start", name))
        if proof.end is False or (
            proof.end is None and (snapshot is controller or proof.worker not in crashed)
        ):
            issues.append(IntegrityIssue("xdist_end", "expected one final run.end", name))
    return issues


def _unique_addresses(snapshots: dict[str, _Snapshot]) -> bool:
    # Each file matched worker:1 through worker:N in physical order. Distinct
    # prefixes then prove global uniqueness without retaining one ID per event.
    return all(s.proof.gap is False for s in snapshots.values()) and len(
        {s.proof.worker for s in snapshots.values()}
    ) == len(snapshots)


@dataclass(frozen=True)
class _LedgerSummary:
    runs: set[str]
    projects: set[str]
    current_schema: bool
    in_order: bool
    typed_merge: bool


_DATE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _dated(value: object) -> bool:
    if not isinstance(value, str) or not _DATE_TIME.fullmatch(value):
        return False
    try:
        # Check calendar and clock ranges independently of Python's version-
        # dependent support for fractional seconds and the Z suffix.
        datetime.fromisoformat(value[:19])
    except ValueError:
        return False
    return True


def _completion_issues(
    document: dict[str, Any], controller: _Snapshot | None
) -> list[IntegrityIssue]:
    issues = []
    end = controller.completion if controller else None
    if end is None:
        issues.append(
            IntegrityIssue("manifest_completion", "no controller run.end for complete manifest")
        )
    status = document.get("run_status")
    if (
        not isinstance(status, str)
        or not status.strip()
        or (end is not None and status != (end.get("run_status") or "unknown"))
    ):
        issues.append(
            IntegrityIssue("manifest_run_status", "invalid or conflicting manifest run_status")
        )
    code = document.get("exit_code")
    if (
        "exit_code" not in document
        or (code is not None and type(code) is not int)
        or (
            end is not None
            and (type(code) is not type(end.get("exit_code")) or code != end.get("exit_code"))
        )
    ):
        issues.append(
            IntegrityIssue("manifest_exit_code", "invalid or conflicting manifest exit_code")
        )
    completed = document.get("completed_at")
    # Older imports can use arbitrary ordering keys as event clocks.
    if not _dated(completed) or (
        end is not None and completed != end.get("ts") and _dated(end.get("ts"))
    ):
        issues.append(
            IntegrityIssue("manifest_completed_at", "invalid or conflicting manifest completed_at")
        )
    return issues


def _selection_issue(
    document: dict[str, Any], controller: _Snapshot | None
) -> IntegrityIssue | None:
    collection = controller.collection if controller else None
    count = document.get("selected_count")
    if "selected_count" in document and not is_count(count):
        return IntegrityIssue("manifest_selected_count", "invalid manifest selected_count")
    cases = document.get("selected")
    if "selected" in document and (
        not isinstance(cases, list) or any(not isinstance(case, dict) for case in cases)
    ):
        return IntegrityIssue("manifest_selection", "invalid manifest selected cases")
    # xdist workers can collect without a controller inventory. A direct
    # writer can also record a count and node IDs without structured cases.
    if collection is None:
        if cases is not None and count is not None and len(cases) != count:
            return IntegrityIssue(
                "manifest_selected_count", "manifest selection size differs from count"
            )
        return None
    if "selected" in collection and (count is None or not is_count(collection["selected"], count)):
        return IntegrityIssue("manifest_selected_count", "selection count differs from controller")
    recorded = collection.get("cases")
    if recorded is None:
        return None
    if not isinstance(recorded, list) or not isinstance(cases, list) or len(recorded) != len(cases):
        return IntegrityIssue("manifest_selection", "selection size differs from controller")
    if "selected" in collection and len(cases) != count:
        return IntegrityIssue(
            "manifest_selected_count", "manifest selection size differs from count"
        )
    # Later secret registration can mask descriptions and expectations.
    # Compare ordered identities, keeping duplicates and same-name variants.
    for saved, original in zip(cases, recorded, strict=True):
        if not isinstance(original, dict) or any(
            saved.get(key) != original.get(key)
            for key in ("project_id", "case_id", "variant_id", "nodeid")
        ):
            return IntegrityIssue(
                "manifest_selection", "selection identity differs from controller"
            )
    return None


def _manifest_issues(
    run_dir: Path,
    snapshots: dict[str, _Snapshot],
    ids: _LedgerSummary,
) -> list[IntegrityIssue]:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return (
            [IntegrityIssue("missing_manifest", "testence/2 run has no run manifest")]
            if ids.current_schema
            else []
        )
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [IntegrityIssue("invalid_manifest", f"run manifest cannot be read: {exc}")]
    if not isinstance(document, dict):
        return [IntegrityIssue("invalid_manifest", "run manifest must be an object")]

    issues: list[IntegrityIssue] = []
    if document.get("schema") != RUN_MANIFEST_SCHEMA:
        issues.append(
            IntegrityIssue(
                "manifest_schema",
                f"unsupported run manifest schema: {document.get('schema')!r}",
            )
        )
    status = document.get("status")
    if status != "complete":
        issues.append(IntegrityIssue("run_not_complete", f"manifest status is {status!r}"))
    else:
        controller = snapshots.get("run.jsonl")
        issues.extend(_completion_issues(document, controller))
        if selection_issue := _selection_issue(document, controller):
            issues.append(selection_issue)

    run_id = document.get("run_id")
    project_id = document.get("project_id")
    if ids.runs and (not isinstance(run_id, str) or run_id not in ids.runs):
        issues.append(IntegrityIssue("manifest_run_id", "manifest run_id does not match ledgers"))
    if ids.projects and (not isinstance(project_id, str) or project_id not in ids.projects):
        issues.append(
            IntegrityIssue("manifest_project_id", "manifest project_id does not match ledgers")
        )

    entries = document.get("ledgers")
    if not isinstance(entries, list):
        issues.append(IntegrityIssue("manifest_ledgers", "manifest ledgers must be an array"))
        return issues
    expected: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            issues.append(IntegrityIssue("manifest_entry", "manifest has an invalid ledger entry"))
            continue
        name = entry["path"]
        if name in expected:
            issues.append(IntegrityIssue("manifest_duplicate", f"duplicate manifest entry: {name}"))
        expected[name] = entry
    if expected.keys() != snapshots.keys():
        missing = sorted(expected.keys() - snapshots.keys())
        extra = sorted(snapshots.keys() - expected.keys())
        issues.append(
            IntegrityIssue(
                "manifest_shards",
                f"ledger set mismatch; missing={missing}, unlisted={extra}",
            )
        )
    for name in sorted(expected.keys() & snapshots.keys()):
        snapshot = snapshots[name]
        entry = expected[name]
        if (
            type(entry.get("bytes")) is not int
            or entry["bytes"] != snapshot.size
            or entry.get("sha256") != snapshot.digest
        ):
            issues.append(IntegrityIssue("manifest_digest", "ledger size or digest mismatch", name))
    return issues


def _event_issues(
    events: list[dict[str, Any]],
    *,
    check_order: bool = False,
    check_merge: bool = False,
    unique_addresses: bool = False,
) -> tuple[list[IntegrityIssue], _LedgerSummary]:
    issues: list[IntegrityIssue] = []
    run_ids: set[str] = set()
    project_ids: set[str] = set()
    current_schema = False
    seen_event_ids: set[str] = set()
    terminal_attempts: set[tuple[str, str, str, str]] = set()
    last_run = last_project = ""
    in_order = check_order
    typed_merge = check_merge and not check_order
    previous_ts: str | None = None
    previous_seq = 0
    for event in events:
        # Check the physical stream while it is already being validated.
        # Equal pairs keep their input order under the stable sort.
        if in_order:
            ts, seq = event.get("ts"), event.get("seq")
            if (
                type(ts) is not str
                or type(seq) is not int
                or (
                    previous_ts is not None
                    and (ts < previous_ts or (ts == previous_ts and seq < previous_seq))
                )
            ):
                in_order = False
            else:
                previous_ts, previous_seq = ts, seq
        elif typed_merge and (
            type(event.get("ts")) is not str or type(event.get("seq")) is not int
        ):
            typed_merge = False
        # Both schemas normalize to nonempty IDs. Most runs have one pair.
        if event["run_id"] != last_run:
            last_run = event["run_id"]
            run_ids.add(last_run)
        if event["project_id"] != last_project:
            last_project = event["project_id"]
            project_ids.add(last_project)
        current_schema = current_schema or "source_schema" not in event
        if not unique_addresses:
            event_id = event["event_id"]
            if event_id in seen_event_ids:
                issues.append(
                    IntegrityIssue("duplicate_event_id", f"duplicate event_id: {event_id}")
                )
            seen_event_ids.add(event_id)
        kind = event.get("kind")
        if kind == "assertion" and (errors := assertion_errors(event)):
            issues.append(
                IntegrityIssue(
                    "invalid_assertion",
                    "assertion has invalid field(s): " + ", ".join(errors),
                )
            )
        if kind != "test.end":
            continue
        identity = (
            str(event.get("project_id") or ""),
            str(event.get("case_id") or ""),
            str(event.get("variant_id") or ""),
            str(event.get("attempt_id") or ""),
        )
        if all(identity):
            if identity in terminal_attempts:
                issues.append(
                    IntegrityIssue(
                        "duplicate_terminal",
                        "attempt has more than one terminal test.end: " + "|".join(identity),
                    )
                )
            terminal_attempts.add(identity)
    # Keep the existing diagnostic order even if duplicates were found first.
    if len(project_ids) > 1:
        issues.insert(
            0, IntegrityIssue("mixed_project_ids", f"multiple project IDs: {sorted(project_ids)}")
        )
    if len(run_ids) > 1:
        issues.insert(0, IntegrityIssue("mixed_run_ids", f"multiple run IDs: {sorted(run_ids)}"))
    return issues, _LedgerSummary(run_ids, project_ids, current_schema, in_order, typed_merge)


def _damage_events(
    events: list[dict[str, Any]], run_dir: Path, issues: list[IntegrityIssue]
) -> list[dict[str, Any]]:
    if not issues:
        return []
    template = events[0] if events else {}
    run_id = str(template.get("run_id") or run_dir.name or "unknown-run")
    project_id = str(template.get("project_id") or "unconfigured")
    last_seq = max((int(event.get("seq") or 0) for event in events), default=0)
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return [
        {
            "v": EVIDENCE_SCHEMA,
            "run": run_id,
            "run_id": run_id,
            "project_id": project_id,
            "worker": "reader",
            "event_id": f"reader:{last_seq + index}",
            "seq": last_seq + index,
            "ts": now,
            "kind": "ledger.damage",
            "integrity_code": issue.code,
            "error": issue.detail,
            **({"path": issue.path} if issue.path else {}),
        }
        for index, issue in enumerate(issues, start=1)
    ]


def _same_inventory(root: Path, paths: list[Path], snapshots: dict[str, _Snapshot]) -> bool:
    # A worker may have appeared while we parsed the controller. Check names
    # even on filesystems where directory timestamps have coarse resolution.
    # Resolve links and nonstandard layouts using the original containment rule.
    with os.scandir(root) as entries:
        names = set()
        for entry in entries:
            name = entry.name
            lower = name.lower()
            if lower == "run.jsonl" or (lower.startswith("run-") and lower.endswith(".jsonl")):
                if entry.is_symlink():
                    return paths == ledger_paths(root)
                names.add(name)
    return names == snapshots.keys() or paths == ledger_paths(root)


def read_run_ledgers(run_dir: Path | str) -> list[dict[str, Any]]:
    """Read valid records and attach explicit damage events for recoverable faults."""

    return _read_ledgers(Path(run_dir), serial=False, chronological=True)


def _clock_key(event: dict[str, Any]) -> tuple[str, int]:
    ts, seq = event.get("ts"), event.get("seq")
    if type(ts) is str and type(seq) is int:
        return ts, seq
    return str(ts or ""), int(seq or 0)


def order_run_events(events: list[dict[str, Any]]) -> None:
    """Merge a captured set of worker events in the standard reader order."""
    # ``seq`` restarts per process and is only a stable within-shard order.
    events.sort(key=_clock_key)


def read_serial_ledger(run_dir: Path | str) -> list[dict[str, Any]]:
    """Read one complete /2 controller ledger in physical order, before reconciliation.

    Raise LedgerIntegrityError on damage, parallel evidence or gaps in sequence.
    Consumers must still validate attempts and outcomes. Failed runs are valid inputs.
    """
    events = _read_ledgers(Path(run_dir), serial=True)
    if not events or events[0].get("kind") != "run.start" or events[-1].get("kind") != "run.end":
        raise LedgerIntegrityError("missing serial run boundaries")
    for line, event in enumerate(events, 1):
        if type(event.get("seq")) is not int or event["seq"] != line:
            raise LedgerIntegrityError(f"invalid serial sequence at line {line}")
        if event.get("worker") != "controller" or "source_schema" in event:
            raise LedgerIntegrityError(f"expected a /2 controller event at line {line}")
        kind = event.get("kind")
        if (
            not isinstance(kind, str)
            or not kind
            or kind == "ledger.damage"
            or (kind == "run.start" and line != 1)
            or (kind == "run.end" and line != len(events))
        ):
            raise LedgerIntegrityError(f"invalid serial event at line {line}")
    return events


def read_pytest_shards(run_dir: Path) -> list[dict[str, Any]]:
    """Keep physical order for per-worker checks and bind addresses to shard files."""
    return _read_ledgers(run_dir, serial=False, pytest_shards=True)


def _read_ledgers(
    root: Path, *, serial: bool, pytest_shards: bool = False, chronological: bool = False
) -> list[dict[str, Any]]:
    paths = ledger_paths(root)
    if serial and (len(paths) != 1 or paths[0].name != "run.jsonl"):
        raise LedgerIntegrityError("expected only the serial controller ledger run.jsonl")
    if not paths:
        return _damage_events(
            [], root, [IntegrityIssue("missing_ledgers", "run has no contained ledger files")]
        )

    events: list[dict[str, Any]] = []
    issues: list[IntegrityIssue] = []
    snapshots = {}
    for path in paths:
        try:
            if path.name in snapshots:
                raise LedgerIntegrityError("duplicate resolved ledger name")
            snapshots[path.name] = _read_shard(
                path,
                events,
                issues,
                serial=serial,
                check_addresses=pytest_shards or len(paths) > 1 or path.name != "run.jsonl",
            )
        except FileNotFoundError:
            # The inventory was already captured. Preserve the remaining
            # shards for diagnosis and mark the run incomplete below.
            continue
    issues.extend(_shard_issues(snapshots, pytest_shards=pytest_shards))
    # Concurrent workers normally interleave, so keep the full merge there.
    event_issues, ids = _event_issues(
        events,
        check_order=chronological and len(paths) == 1,
        check_merge=chronological and len(paths) > 1,
        unique_addresses=_unique_addresses(snapshots),
    )
    if len(ids.runs) == 1 and any(s.proof.conflicting_alias for s in snapshots.values()):
        # Mixed run IDs already have a run-wide diagnostic. Never echo the alias.
        issues.append(IntegrityIssue("run_alias_mismatch", "run alias does not match run_id"))
    issues.extend(event_issues)
    issues.extend(_manifest_issues(root, snapshots, ids))
    # Metadata is a concurrent-change guard only. It never replaces a digest.
    try:
        stable = (
            len(snapshots) == len(paths)
            and _same_inventory(root, paths, snapshots)
            and all(_stamp(path) == snapshots[path.name].stamp for path in paths)
        )
    except OSError:
        stable = False
    if not stable:
        issues.append(IntegrityIssue("ledger_changed", "ledger files changed while reading"))
    if serial and issues:
        raise LedgerIntegrityError("invalid serial ledger: " + ", ".join(i.code for i in issues))
    events.extend(_damage_events(events, root, issues))
    # Damage events were appended after the scan, so their order is unknown.
    if ids.typed_merge and not issues:
        # All shards use canonical clocks. Preserve physical order for ties.
        events.sort(key=itemgetter("ts", "seq"))
    elif chronological and (issues or not ids.in_order):
        order_run_events(events)
    return events
