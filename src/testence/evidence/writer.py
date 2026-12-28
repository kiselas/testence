"""Append-only run.jsonl writer.

Crash-safety over cleverness: every event is flushed on write, so a hung browser or
killed process still leaves a readable ledger up to the last completed action —
the evidence must survive exactly the situations it exists for.

Flushing hands the line to the operating system, which keeps it through the death of
the process; only ``fsync`` keeps it through the death of the machine. That costs
milliseconds per call on Windows, and two events a step made it seconds a run, so
``durability`` decides when it happens. ``test`` (the default) syncs at the end of
each test, on any event that records a failure or an error, at the run's manifest
checkpoints, when a failure pack binds the ledger, and at close: whatever a failed
test leaves behind is on disk before its pack is read. ``step`` syncs every event.

**One file per process, never per run.** The lock here is a ``threading.Lock``,
which means nothing between processes: four workers appending to one ``run.jsonl``
lost 27 % of events and produced torn lines. So a worker writes
``run-<worker>.jsonl`` beside the controller's ``run.jsonl`` and the readers
(``metrics``, ``report``) merge every ``run*.jsonl`` in the directory. All workers
share one run directory, named by ``TESTENCE_RUN_ID`` — set once by the pytest
plugin before xdist spawns anyone, and inherited from there.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import secrets
import tempfile
import threading
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Callable

from testence.contracts.versions import RUN_MANIFEST_SCHEMA
from testence.identity import UNKNOWN_PROJECT_ID, proof_id, source_case_id

from .events import Event
from .sanitize import (
    DEFAULT_POLICY,
    FULL_SECTION_CHAR_LIMIT,
    LEDGER_STRING_LIMIT,
    RedactionPolicy,
    _fixed_policy,
    _LedgerMemo,
    _PreparedSecrets,
    _sanitize,
    _SecretHistory,
    redact_document_text,
    sanitize,
    sanitize_text,
)

#: Environment variable carrying the run id to every xdist worker, so all of them
#: write into one run directory instead of inventing a directory each.
RUN_ID_ENV = "TESTENCE_RUN_ID"
#: Set by pytest-xdist in each worker process; empty in a single-process run.
WORKER_ENV = "PYTEST_XDIST_WORKER"
#: Controller events after which the run manifest is checkpointed.
_MANIFEST_CHECKPOINTS = frozenset({"run.start", "collection.end", "run.end"})
#: When the ledger is synced to disk; see the module docstring.
DURABILITY_MODES = ("test", "step")
_FAILED_STATUSES = frozenset({"fail", "failed", "broken", "error"})
_DEVICE_NAME = re.compile(r"(?i)(?:con|prn|aux|nul|(?:com|lpt)[0-9¹²³])(?:\.|$)")
# Only independent fields, never a name/value pair or mutable user parameters.
_BOUND_STRINGS = frozenset(
    "project_id case_id variant_id attempt_id proof_id run_id plan_digest test_digest policy_digest".split()
)


class _HistoryMemo:
    """Local to one projection. A newly registered secret invalidates every decision."""

    def __init__(self) -> None:
        self._scope: tuple[_PreparedSecrets, RedactionPolicy, int] | None = None
        self._memo = _LedgerMemo()

    def for_scope(
        self, secrets: _PreparedSecrets, policy: RedactionPolicy, limit: int
    ) -> _LedgerMemo:
        current = self._scope
        if current is None:
            self._scope = (secrets, policy, limit)
        elif current[0] is not secrets or current[1] is not policy or current[2] != limit:
            self._scope = (secrets, policy, limit)
            self._memo = _LedgerMemo()
        return self._memo


class _BoundPlan(dict[str, Any]):
    """A writer-owned copy, unlike a live mapping supplied inside identity."""


@dataclass
class _Artifacts:
    label: str
    directory: Path
    next_attachment: int = 1


def _claim_directory(root: Path, label: str) -> Path:
    """Keep the familiar first name, never share a folder across writers or attempts."""
    directory = root / label
    try:
        directory.mkdir()
    except FileExistsError:
        # Atomic creation also covers other workers racing for the same visible name.
        # Preserve relative roots on Python versions where mkdtemp returns an absolute path.
        claimed = tempfile.mkdtemp(prefix=label[:70] + "-", dir=root)
        directory = root / Path(claimed).name
    return directory


def _records_failure(kind: str, payload: Mapping[str, Any]) -> bool:
    """Whether an event is part of a failure: the evidence a pack must not lose."""
    if kind == "test.end" or kind in _MANIFEST_CHECKPOINTS:
        return True
    status = payload.get("status")
    return bool(
        (isinstance(status, str) and status.lower() in _FAILED_STATUSES)
        or payload.get("ok") is False
        or payload.get("outcome") == "failed"
        or payload.get("error")
    )


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"r-{stamp}-{secrets.token_hex(3)}"


def ledger_paths(run_dir: Path | str) -> list[Path]:
    """Every ledger file of a run, controller first then workers in name order.

    A reader must go through this rather than opening ``run.jsonl``: under xdist
    the controller's file holds only run.start/run.end and all the test events
    live in the per-worker files.
    """
    run_dir = Path(run_dir)
    run_root = run_dir.resolve()

    def contained_file(path: Path) -> Path | None:
        try:
            resolved = path.resolve()
            resolved.relative_to(run_root)
        except (OSError, RuntimeError, ValueError):
            return None
        return resolved if resolved.is_file() else None

    main = contained_file(run_dir / "run.jsonl")
    workers = [
        resolved
        for path in sorted(run_dir.glob("run-*.jsonl"))
        if (resolved := contained_file(path)) is not None
    ]
    return ([main] if main is not None else []) + workers


def _worker_digest(path: Path) -> tuple[int, str]:
    """Count and hash the same bytes, even if a worker is still appending."""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        buffer = bytearray(256 * 1024)
        view = memoryview(buffer)
        while count := stream.readinto(buffer):
            digest.update(view[:count])
            size += count
    return size, digest.hexdigest()


#: One attachment's size ceiling: a run keeps what a report should carry, not a recording.
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
_TEXT_TYPES = ("application/json", "application/xml", "application/yaml", "application/x-ndjson")


def _is_text(media_type: str) -> bool:
    base = media_type.partition(";")[0].strip().lower()
    return base.startswith("text/") or base in _TEXT_TYPES or base.endswith(("+json", "+xml"))


class EvidenceWriter:
    """One writer per process; safe to call from callbacks on other threads."""

    def __init__(
        self,
        runs_root: Path | str,
        run_id: str | None = None,
        worker: str | None = None,
        project_id: str = UNKNOWN_PROJECT_ID,
        redact_values: tuple[str, ...] | list[str] = (),
        redaction_policy: RedactionPolicy = DEFAULT_POLICY,
        *,
        deferred: bool = False,
        durability: str = "test",
    ) -> None:
        """``deferred`` keeps the events in memory and touches no file until
        :meth:`activate`; :meth:`close` before that leaves nothing on disk. The
        pytest plugin opens a session this way unless it was asked to record, and
        activates it only when a test uses Testence, so installing the package does
        not make an unrelated suite write run directories. ``durability`` is
        ``test`` or ``step`` (module docstring)."""
        if durability not in DURABILITY_MODES:
            raise ValueError(f"durability must be one of {', '.join(DURABILITY_MODES)}")
        self.durability = durability
        self.run_id = run_id or os.environ.get(RUN_ID_ENV) or new_run_id()
        self.worker = worker if worker is not None else os.environ.get(WORKER_ENV, "")
        self.project_id = project_id
        self.run_dir = Path(runs_root) / self.run_id
        name = f"run-{self.worker}.jsonl" if self.worker else "run.jsonl"
        self.path = self.run_dir / name
        self._ledger_sha = hashlib.sha256()
        self._ledger_bytes = 0
        self._fh: BinaryIO | None = None
        self._closed = False
        self._pending: list[tuple[str, bytes]] = []
        self._write_failed = False
        self._lock = threading.Lock()
        self._seq = 0
        self._secret_history = _SecretHistory()
        self._redact_values = self._secret_history.extend(value for value in redact_values if value)
        self._policy = redaction_policy
        self._fixed_policy = _fixed_policy(redaction_policy)
        self._event_memo: tuple[str, _LedgerMemo] | None = None
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self._timing_sink: Callable[[dict[str, Any]], None] | None = None
        self._test_context: dict[str, dict[str, Any]] = {}
        self._artifacts: dict[str, _Artifacts] = {}
        self._masked_bindings: dict[str, tuple[str, dict[str, Any]]] = {}
        self._recorded_inventory: set[str] = set()
        self._pytest_nodeids: dict[str, str] = {}
        self._failed_oracle_diffs: dict[str, list[dict[str, Any]]] = {}
        self._manifest: dict[str, Any] | None = None
        if not deferred:
            self.activate()

    @property
    def active(self) -> bool:
        """The ledger is on disk and every further event is written through."""
        return self._fh is not None and not self._write_failed

    def _require_intact_ledger(self) -> None:
        if self._write_failed:
            raise OSError("cannot continue after an evidence ledger write failure")

    def activate(self) -> None:
        """Create the ledger and write every event held so far, in order."""
        with self._lock:
            self._require_intact_ledger()
            if self._fh is not None or self._closed:
                return
            self.run_dir.mkdir(parents=True, exist_ok=True)
            # The manifest digests this ledger at every checkpoint. The writer owns
            # the file, so it hashes what it appends instead of reading it back:
            # rereading a file just written is the slow part on Windows, where the
            # scanner opens it first. A run id reused by a later session in this
            # process appends, so the hash starts from whatever the file holds.
            existing = self.path.read_bytes() if self.path.is_file() else b""
            if existing and not existing.endswith(b"\n"):
                self._write_failed = True
                raise OSError("cannot append to an unterminated evidence ledger")
            self._ledger_sha = hashlib.sha256(existing)
            self._ledger_bytes = len(existing)
            self._fh = open(self.path, "ab")
            pending, self._pending = self._pending, []
            for _kind, line in pending:
                self._append(line, sync=False)
            self._flush_ledger(sync=True)
            if not self.worker:
                # The caller can change the returned Event after emit. Build
                # deferred checkpoints from the exact records we flushed.
                for kind, line in pending:
                    if kind in _MANIFEST_CHECKPOINTS:
                        record = json.loads(line)
                        self._write_run_manifest(kind, record["ts"], record)

    def _flush_ledger(self, *, sync: bool) -> None:
        assert self._fh is not None
        try:
            self._fh.flush()
            if sync:
                os.fsync(self._fh.fileno())
        except OSError:
            self._write_failed = True
            raise

    def _append(self, encoded: bytes, *, sync: bool = True) -> None:
        assert self._fh is not None
        try:
            if self._fh.write(encoded) != len(encoded):
                raise OSError("incomplete evidence ledger write")
        except OSError:
            # A partial write may still reach disk. Never certify a later
            # checkpoint from the digest of just the completed records.
            self._write_failed = True
            raise
        self._flush_ledger(sync=sync)
        self._ledger_sha.update(encoded)
        self._ledger_bytes += len(encoded)

    def bind_test(
        self,
        test_id: str,
        *,
        identity: Mapping[str, Any] | None = None,
        plan: Mapping[str, Any] | None = None,
        claims: list[str] | tuple[str, ...] = (),
        assertions: list[Mapping[str, Any]] | tuple[Mapping[str, Any], ...] = (),
        plan_digest: str | None = None,
        test_digest: str | None = None,
        policy_digest: str | None = None,
        pytest_nodeid: str | None = None,
    ) -> None:
        """Bind the contract and record its assertion inventory at attempt boundaries.

        The binding is intentionally writer-side: DSL steps, network callbacks and
        oracle helpers should not each need to remember traceability fields.
        """
        with self._lock:
            # A custom oracle may pass request.node.nodeid with xdist's suffix.
            self._event_memo = None
            self._recorded_inventory.discard(test_id)
            self._masked_bindings.pop(test_id, None)
            self._artifacts.pop(test_id, None)
            self._failed_oracle_diffs.pop(test_id, None)
            # Only the exact active pytest ID can refer to this attempt.
            if pytest_nodeid is not None and test_id in self._test_context:
                self._forget_nodeids(test_id)
            if pytest_nodeid and pytest_nodeid != test_id:
                self._pytest_nodeids[pytest_nodeid] = test_id
            self._test_context[test_id] = {
                **dict(identity or {}),
                **({"plan": _BoundPlan(plan)} if plan else {}),
                "claims": list(claims),
                "assertions": [dict(assertion) for assertion in assertions],
                **({"plan_digest": plan_digest} if plan_digest else {}),
                **({"test_digest": test_digest} if test_digest else {}),
                **({"policy_digest": policy_digest} if policy_digest else {}),
            }

    def context_for(self, test_id: str) -> dict[str, Any]:
        with self._lock:
            test_id = self._pytest_nodeids.get(test_id, test_id)
            context = self._test_context.get(test_id) or {}
            result = dict(context)
            if isinstance(result.get("plan"), dict):
                result["plan"] = dict(result["plan"])
            if isinstance(result.get("claims"), list):
                result["claims"] = list(result["claims"])
            if isinstance(result.get("assertions"), list):
                result["assertions"] = [dict(item) for item in result["assertions"]]
            return result

    def last_oracle_diff(self, test_id: str) -> list[dict[str, Any]] | None:
        with self._lock:
            test_id = self._pytest_nodeids.get(test_id, test_id)
            diffs = self._failed_oracle_diffs.get(test_id)
            return deepcopy(diffs) if diffs else None

    def _forget_nodeids(self, test_id: str) -> None:
        for nodeid, bound in list(self._pytest_nodeids.items()):
            if bound == test_id:
                del self._pytest_nodeids[nodeid]

    def unbind_test(self, test_id: str) -> None:
        with self._lock:
            self._event_memo = None
            test_id = self._pytest_nodeids.get(test_id, test_id)
            self._forget_nodeids(test_id)
            self._test_context.pop(test_id, None)
            self._artifacts.pop(test_id, None)
            self._masked_bindings.pop(test_id, None)
            self._recorded_inventory.discard(test_id)
            self._failed_oracle_diffs.pop(test_id, None)

    def observe_timings(self, sink: Callable[[dict[str, Any]], None]) -> None:
        """Stream timing fields without a second JSON encoding or ledger read."""
        self._timing_sink = sink

    def add_listener(self, listener: Callable[[dict[str, Any]], None]) -> None:
        """Receive a private copy of each redacted event, exactly as serialized."""
        self._listeners.append(listener)

    def emit(self, kind: str, test: str | None = None, **payload: Any) -> Event:
        event, line = self._emit(kind, test, payload)
        if self._listeners:
            for listener in list(self._listeners):
                # A listener may retain or mutate even nested fields. Decode from the
                # same redacted line, independently of other listeners and the Event.
                document = json.loads(line)
                try:
                    listener(document)
                except Exception as exc:  # noqa: BLE001 - a sink never changes the run
                    if kind != "note":
                        self._emit(
                            "note",
                            None,
                            {
                                "text": "evidence listener failed",
                                "error": f"{type(exc).__name__}: {exc}",
                            },
                        )
        return event

    def _masked_binding(self, test: str) -> tuple[str, dict[str, Any]]:
        if test not in self._masked_bindings:
            context = self._test_context[test]
            fixed: dict[str, Any] = {
                key: value
                for key, value in context.items()
                if key in _BOUND_STRINGS and type(value) is str
            }
            if all(type(claim) is str for claim in context["claims"]):
                fixed["claims"] = context["claims"]
            plan = context.get("plan")
            if isinstance(plan, _BoundPlan) and all(
                type(k) is str and type(v) is str for k, v in plan.items()
            ):
                fixed["plan"] = plan
            # Keep the test label's free-text rules and 500-character limit.
            # The payload's nodeid is a separate, policy-sensitive field.
            self._masked_bindings[test] = (
                sanitize_text(test, secrets=self._redact_values, policy=self._policy, limit=500),
                sanitize(fixed, secrets=self._redact_values, policy=self._policy),
            )
        return self._masked_bindings[test]

    def _masked_fields(self, test: str, kind: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Under the writer lock, reuse only unchanged strings within one bound attempt."""
        current = self._event_memo
        if current is None or current[0] != test or kind == "test.start":
            current = (test, _LedgerMemo())
        self._event_memo = None if kind == "test.end" or self._closed else current
        # The recursive walk still handles every key, name/value pair and mutable
        # container. Never share decisions with attachments or other string limits.
        return _sanitize(
            fields, self._redact_values, "", LEDGER_STRING_LIMIT, self._policy, current[1]
        )

    def _emit(self, kind: str, test: str | None, payload: dict[str, Any]) -> tuple[Event, str]:
        with self._lock:
            self._require_intact_ledger()
            merged: dict[str, Any] = {}
            if test is not None:
                test = self._pytest_nodeids.get(test, test)
                merged.update(self._test_context.get(test) or {})
                # Identity and digests travel on every event. Avoid re-sanitizing
                # the entire inventory per step once its declaration is on record.
                if test in self._recorded_inventory and kind not in ("test.start", "test.end"):
                    merged.pop("assertions", None)
                if not merged.get("case_id"):
                    case_id = source_case_id(test)
                    attempt_id = "attempt-direct-1"
                    merged.update(
                        {
                            "project_id": self.project_id,
                            "case_id": case_id,
                            "variant_id": "default",
                            "attempt_id": attempt_id,
                            "run_id": self.run_id,
                            "proof_id": proof_id(self.run_id, case_id, "default", attempt_id),
                            "parameters": {},
                        }
                    )
            merged.update(payload)
            safe_test: str | None = None
            if (
                type(test) is str
                and self._fixed_policy
                and test in self._test_context
                and self._test_context[test].get("case_id")
                and all(type(key) is str for key in merged)
            ):
                safe_test, fixed = self._masked_binding(test)
                fresh = {k: v for k, v in merged.items() if k not in fixed or k in payload}
                clean = self._masked_fields(test, kind, fresh)
                # Never leave a raw value in place if redaction drops or renames a field.
                if clean.keys() != fresh.keys():
                    raise ValueError("redaction changed event field names")
                # Both maps replace existing slots. Explicit fields win while
                # the original ledger order and mutable-result isolation remain.
                merged.update(fixed)
                merged.update(clean)
                if "claims" not in clean and isinstance(merged.get("claims"), list):
                    merged["claims"] = list(merged["claims"])
                if "plan" not in clean and isinstance(merged.get("plan"), dict):
                    merged["plan"] = dict(merged["plan"])
            elif kind == "collection.end" and test is None:
                merged = self._mask_inventory(merged)
            else:
                merged = sanitize(merged, secrets=self._redact_values, policy=self._policy)
                if test is not None:
                    safe_test = sanitize_text(
                        test, secrets=self._redact_values, policy=self._policy, limit=500
                    )
            event = Event(
                kind=kind,
                run=self.run_id,
                project_id=self.project_id,
                worker=self.worker or "controller",
                test=safe_test,
                payload=merged,
            )
            event.stamp(self._seq + 1)
            line = event.to_json() + "\n"
            # Validate before committing seq or queuing a deferred record.
            encoded = line.encode("utf-8")
            self._seq = event.seq
            if self._fh is not None:
                self._append(
                    encoded, sync=self.durability == "step" or _records_failure(kind, merged)
                )
                if not self.worker and kind in _MANIFEST_CHECKPOINTS:
                    self._write_run_manifest(kind, event.ts, merged)
            elif not self._closed:
                self._pending.append((kind, encoded))
            if test is not None and kind == "test.start":
                if test not in self._test_context:
                    # Standalone writers can delimit attempts without bind_test().
                    self._artifacts.pop(test, None)
                if "assertions" not in payload and merged.get("assertions"):
                    self._recorded_inventory.add(test)
                else:
                    self._recorded_inventory.discard(test)
            elif test is not None and kind == "test.end":
                self._recorded_inventory.discard(test)
            if self._timing_sink is not None and kind in {
                "step.start",
                "step.end",
                "test.start",
                "test.waits",
                "note",
                "run.end",
            }:
                # Preserve ledger order across threads. The observer only consumes
                # redacted fields and must never call back into the writer.
                try:
                    self._timing_sink(
                        {
                            "kind": kind,
                            "test": safe_test,
                            "worker": event.worker,
                            **{
                                k: merged[k]
                                for k in (
                                    "attempt_id",
                                    "step",
                                    "depth",
                                    "children",
                                    "source_line",
                                    "duration_ms",
                                    "status",
                                    "lifecycle_phase",
                                    "nested_in",
                                    "ok",
                                    "skipped",
                                    "reused",
                                    "by_op",
                                    "wait_sites",
                                )
                                if k in merged
                            },
                        }
                    )
                except Exception:
                    # A missing run.end alerts the terminal to use the ledger instead.
                    self._timing_sink = None
            if (
                kind in {"oracle", "assertion"}
                and test is not None
                and (merged.get("ok") is False or merged.get("outcome") == "failed")
            ):
                diffs = merged.get("diff")
                if isinstance(diffs, list):
                    # The returned Event is mutable, including nested UI/API values.
                    self._failed_oracle_diffs[test] = deepcopy(
                        [row for row in diffs if isinstance(row, dict)]
                    )
        return event, line

    def _mask_inventory(self, document: dict[str, Any]) -> dict[str, Any]:
        # A collection and each manifest checkpoint can contain the entire
        # inventory. Recheck it with the current secrets, never an earlier memo.
        if not self._fixed_policy:
            return sanitize(document, secrets=self._redact_values, policy=self._policy)
        return _sanitize(
            document, self._redact_values, "", LEDGER_STRING_LIMIT, self._policy, _LedgerMemo()
        )

    def _write_run_manifest(self, kind: str, timestamp: str, payload: dict[str, Any]) -> None:
        """Atomically checkpoint controller-owned run identity and shard digests."""

        target = self.run_dir / "manifest.json"
        previous = self._manifest
        if previous is None:
            # Read once: after this checkpoint the controller is its only writer.
            previous = {}
            if target.is_file():
                try:
                    loaded = json.loads(target.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        previous = loaded
                except (OSError, json.JSONDecodeError):
                    previous = {}

        own = self.path.resolve()
        ledgers = []
        for path in ledger_paths(self.run_dir):
            if path == own:
                size, digest = self._ledger_bytes, self._ledger_sha.hexdigest()
            else:  # a worker's ledger, written by another process
                size, digest = _worker_digest(path)
            ledgers.append({"path": path.name, "bytes": size, "sha256": digest})
        document: dict[str, Any] = {
            "schema": RUN_MANIFEST_SCHEMA,
            "project_id": self.project_id,
            "run_id": self.run_id,
            "status": "complete" if kind == "run.end" else "running",
            "ledgers": ledgers,
        }
        if previous.get("selected") is not None:
            document["selected"] = previous["selected"]
        if kind == "collection.end":
            document["selected"] = payload.get("cases") or []
            document["selected_count"] = int(payload.get("selected") or 0)
        elif previous.get("selected_count") is not None:
            document["selected_count"] = previous["selected_count"]
        if kind == "run.end":
            document["run_status"] = payload.get("run_status") or "unknown"
            document["exit_code"] = payload.get("exit_code")
            document["completed_at"] = timestamp

        document = self._mask_inventory(document)
        self._manifest = document
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(document, ensure_ascii=False, indent=1) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)

    def mask_text(self, text: str) -> str:
        """``text`` with the run's secrets and credential forms masked, not clipped.

        For text a caller clips afterwards: clipping first can cut a secret in half, and
        the half that is left matches no known form.
        """
        return sanitize_text(
            text, secrets=self._redact_values, policy=self._policy, limit=FULL_SECTION_CHAR_LIMIT
        )

    def sanitized(
        self, value: Any, *, limit: int = 16_384, _history: _HistoryMemo | None = None
    ) -> Any:
        """Sanitize a pack value with the same policy as the ledger."""
        if _history is not None and self._fixed_policy:
            secrets = self._redact_values
            memo = _history.for_scope(secrets, self._policy, limit)
            return _sanitize(value, secrets, "", limit, self._policy, memo)
        return sanitize(value, secrets=self._redact_values, policy=self._policy, limit=limit)

    def ledger_checkpoint(self) -> dict[str, Any]:
        """Bind the flushed prefix of this writer's shard, excluding later appends."""
        with self._lock:
            self._require_intact_ledger()
            if self._fh is not None and not self._fh.closed:
                # A failure pack binds this prefix: it is on disk before the pack is.
                self._flush_ledger(sync=True)
            return {
                "path": self.path.name,
                "bytes": self._ledger_bytes,
                "sha256": self._ledger_sha.hexdigest(),
            }

    @property
    def redact_values(self) -> tuple[str, ...]:
        return self._redact_values.values

    def remember_secret(self, value: str) -> None:
        """Mask ``value`` in every later event, as a configured secret is masked.

        For credentials that exist only at run time: a token the login produced.
        """
        with self._lock:
            if value and value not in self._redact_values.values:
                self._redact_values = self._secret_history.extend((value,))
                self._masked_bindings.clear()
                self._event_memo = None

    @property
    def redaction_policy(self) -> RedactionPolicy:
        return self._policy

    def test_dir(self, test_id: str) -> Path:
        """Return the directory claimed by this attempt, including its pytest alias."""
        return self._artifacts_for(test_id).directory

    def _artifacts_for(self, test_id: str) -> _Artifacts:
        # An artifact on disk needs the ledger that points at it.
        if not self.active:
            self.activate()
        with self._lock:
            test_id = self._pytest_nodeids.get(test_id, test_id)
            # A secret learned since the first attachment can change the safe name.
            redacted_id = sanitize_text(
                test_id, secrets=self._redact_values, policy=self._policy, limit=80
            )
            safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in redacted_id)[:80]
            safe = safe.rstrip(".") or "test"
            lower = safe.casefold()
            if (
                lower in {"manifest.json", "report.html"}
                or (lower.startswith("run") and lower.endswith(".jsonl"))
                or _DEVICE_NAME.match(safe)
            ):
                safe = "test-" + safe[:75]
            current = self._artifacts.get(test_id)
            if current is None or current.label != safe:
                current = _Artifacts(safe, _claim_directory(self.run_dir, safe))
                self._artifacts[test_id] = current
            return current

    def attach(
        self,
        test_id: str,
        name: str,
        data: bytes | str,
        media_type: str | None = None,
    ) -> dict[str, Any]:
        """Keep a file of the test's own (a log, a payload, a picture) with its evidence.

        Text is redacted like every other evidence file; a binary file cannot be, so it
        is stored as given and marked ``redaction: none`` (the trace and video rule).
        Returns the recorded ``attachment`` event fields.
        """
        label = sanitize_text(
            str(name).strip(), secrets=self._redact_values, policy=self._policy, limit=120
        )
        if not label:
            raise ValueError("an attachment needs a name")
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        if len(raw) > MAX_ATTACHMENT_BYTES:
            raise ValueError(
                f"attachment {label!r} is {len(raw)} bytes; the limit is {MAX_ATTACHMENT_BYTES}"
            )
        kind = media_type or mimetypes.guess_type(label)[0]
        kind = kind or ("text/plain" if isinstance(data, str) else "application/octet-stream")
        suffix = mimetypes.guess_extension(kind) or Path(label).suffix or ".bin"
        stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(label).stem)[:60]
        redaction = "none"
        if _is_text(kind):
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"attachment {label!r} is declared {kind} but is not UTF-8"
                ) from exc
            raw = redact_document_text(
                text, suffix=suffix, policy=self._policy, secrets=self._redact_values
            ).encode("utf-8")
            redaction = "redacted"
        artifacts = self._artifacts_for(test_id)
        directory = artifacts.directory / "attachments"
        while True:
            with self._lock:
                number = artifacts.next_attachment
                if number == 1:
                    directory.mkdir(exist_ok=True)
                artifacts.next_attachment += 1
            target = directory / f"{number:03d}-{stem or 'file'}{suffix}"
            try:
                stream = target.open("xb")
            except FileExistsError:
                continue
            with stream:
                stream.write(raw)
            break
        fields = {
            "name": label,
            "path": target.relative_to(self.run_dir).as_posix(),
            "media_type": kind,
            "size": len(raw),
            "redaction": redaction,
        }
        self.emit("attachment", test=test_id, **fields)
        return fields

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._event_memo = None
            self._pending = []
            if self._fh is not None and not self._fh.closed:
                try:
                    self._flush_ledger(sync=True)
                finally:
                    self._fh.close()

    def __enter__(self) -> "EvidenceWriter":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
