"""Parsed view of a ledger, shared by every exporter (ADR-0013).

Exporters receive this, never raw files: grouping, the step tree and timestamp
arithmetic happen once here, so writing a new exporter is a formatting exercise.

Every field is tolerant of absence. The input adapter maps legacy ``testence/1``
events into the ``testence/2`` reader model and marks missing proof unverified.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from testence.allure_compat import ALLURE_ID_LABELS, with_dynamic
from testence.evidence.reconcile import RequestOwners, reconcile_events
from testence.evidence.sanitize import DEFAULT_POLICY, RedactionPolicy, redact_document_text
from testence.identity import AttemptKey, attempt_coordinates
from testence.status import execution_failed, normalize_execution_status

# Files an evidence pack may contain, in the order a reader should meet them:
# the machine index first, then the triage contract, then the raw sections.
PACK_FILES = (
    "pack.json",
    "manifest.json",
    "TRIAGE.md",
    "verdict.json",
    "verdict.template.json",
    "aria.txt",
    "network.jsonl",
    "console.txt",
    "oracle.json",
    "heal.json",
    "browser.json",
    "screenshot.png",
)

#: Which pack files an export may ship. ``minimal`` drops the sections most likely
#: to carry application data: raw traffic, the visible page text and pixels.
ATTACHMENT_POLICIES = ("full", "minimal", "none", "raw")
_MINIMAL_EXCLUDED = frozenset({"network.jsonl", "aria.txt", "screenshot.png"})
_TEXT_SUFFIXES = frozenset({".json", ".jsonl", ".txt", ".md"})

#: Media types for shipped pack files. ``.jsonl`` has no registered type a report
#: viewer renders; text/plain keeps it readable in the browser.
MIME_TYPES = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".json": "application/json",
    ".jsonl": "text/plain",
    ".png": "image/png",
    ".zip": "application/zip",
    ".webm": "video/webm",
}


def parse_ts(ts: str | None) -> datetime | None:
    """Parse an envelope timestamp. Returns None rather than raising: a malformed
    ``ts`` must not cost an entire export."""
    if not ts:
        return None
    text = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def epoch_ms(moment: datetime | None) -> int | None:
    return None if moment is None else int(moment.timestamp() * 1000)


@dataclass
class Step:
    """One step, with its children — nesting is real, not implied by ``depth``.

    A composite ActionMap method contains its primitives, and its duration already
    includes theirs (see ``children`` in docs/en/evidence-schema.md). Exporters that
    sum durations must therefore walk leaves only.
    """

    step: str
    intent: str = ""
    target: str | None = None
    status: str = "ok"
    duration_ms: float = 0.0
    error: str | None = None
    start: datetime | None = None
    stop: datetime | None = None
    substeps: list[Step] = field(default_factory=list)
    #: The recorded call when this step is an ``api.request``: ``method``, ``url``,
    #: ``status`` or ``error``, ``request`` and ``response``, as the ledger has them.
    http: dict[str, Any] | None = None

    @property
    def failed(self) -> bool:
        return self.status not in ("ok", "pass", "passed")


@dataclass
class FixturePhase:
    name: str
    status: str
    duration_ms: float = 0.0
    start: datetime | None = None
    stop: datetime | None = None
    error: str | None = None


@dataclass
class Test:
    """One test case as the ledger saw it."""

    name: str
    project_id: str = ""
    case_id: str = ""
    variant_id: str = "default"
    attempt_id: str = ""
    proof_id: str = ""
    parameters: dict[str, str] = field(default_factory=dict)
    nodeid: str = ""
    file: str = ""
    markers: tuple[str, ...] = ()
    allure_id: str = ""
    owner: str = ""
    risk: str = ""
    requirements: tuple[dict[str, str], ...] = ()
    issues: tuple[dict[str, str], ...] = ()
    plan_id: str = ""
    plan_path: str = ""
    claim_ids: tuple[str, ...] = ()
    status: str = "not_run"
    assurance: str = "unverified"
    assurance_reasons: tuple[str, ...] = ()
    phase: str = ""
    duration_ms: float = 0.0
    start: datetime | None = None
    stop: datetime | None = None
    error: str | None = None
    steps: list[Step] = field(default_factory=list)
    fixtures: list[FixturePhase] = field(default_factory=list)
    oracles: list[dict[str, Any]] = field(default_factory=list)
    pack_dir: str | None = None
    pack_sections: dict[str, int] = field(default_factory=dict)
    #: allure-pytest-compatible identity and declared metadata (``test.start.allure``).
    allure: dict[str, Any] = field(default_factory=dict)
    #: ``assertion``/``oracle`` (the product disagreed) or ``infrastructure``/``test_code``.
    error_kind: str = ""
    #: Bounded, redacted pytest failure representation.
    error_trace: str = ""
    #: Run-relative screenshot of a passing test (``evidence.screenshots: always``).
    screenshot: str = ""
    #: Test-management case ids by system (``testrail``, ``xray``, ...), as declared.
    tms: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Playwright trace and video files (``evidence.trace``/``video``), stored raw.
    recordings: list[dict[str, str]] = field(default_factory=list)
    #: Files the test attached itself (``ex.attach``, ``allure.attach``).
    attachments: list[dict[str, Any]] = field(default_factory=list)
    #: This attempt was repeated (``--testence-reruns``); the test's outcome is a
    #: later attempt, which lists this one in ``reruns``.
    rerun: bool = False
    #: Attempts before this final one, oldest first (``rerun`` is true on each).
    reruns: list["Test"] = field(default_factory=list)
    #: Passed after one or more failed attempts.
    flaky: bool = False

    def __post_init__(self) -> None:
        if not self.nodeid:
            self.nodeid = self.name

    @property
    def failed(self) -> bool:
        return execution_failed(self.status)


@dataclass(slots=True)
class _Attempt:
    """Keep interleaved step stacks and the latest parameter snapshot per attempt."""

    test: Test
    stack: list[Step] = field(default_factory=list)
    parameters: dict[Any, Any] | None = None


@dataclass
class LoadedRun:
    """A whole run: what the exporters format.

    ``events`` stays available as an escape hatch, but an exporter reaching for it
    is a signal that this model is missing a view the format genuinely needs.
    """

    run_id: str = ""
    project_id: str = ""
    schema: str = ""
    testence_version: str = ""
    fingerprint: dict[str, Any] = field(default_factory=dict)
    start: datetime | None = None
    stop: datetime | None = None
    duration_ms: float = 0.0
    run_status: str = "unknown"
    #: ``allure-pytest`` (default) or ``nodeid``, as the run recorded it.
    allure_naming: str = "allure-pytest"
    #: ``values`` (redacted display values, default) or ``digest``.
    allure_parameters: str = "values"
    integrity_errors: list[dict[str, str]] = field(default_factory=list)
    #: Allure test plan entries that matched no collected test (``testplan.unresolved``).
    testplan_unresolved: list[dict[str, str]] = field(default_factory=list)
    #: What ``target_info`` answered when the run started and ended (``target.info``).
    target_start: dict[str, Any] | None = None
    target_end: dict[str, Any] | None = None
    tests: list[Test] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    run_dir: Path = Path()
    redaction_policy: RedactionPolicy = DEFAULT_POLICY
    attachments: str = "full"

    @property
    def target_changed(self) -> bool:
        """The target answered differently at the end of the run than at its start."""
        return bool(self.target_end and self.target_end.get("changed"))

    def target_properties(self) -> dict[str, str]:
        """``target.<field>`` (or ``target.body``) of the first read, for a report's
        environment; ``target.changed`` when the build moved during the run."""
        values: dict[str, str] = {}
        record = self.target_start or {}
        if "error" in record:
            values["target.error"] = str(record["error"])
        for name, value in (record.get("fields") or {}).items():
            values[f"target.{name}"] = "" if value is None else str(value)
        if "body" in record:
            values["target.body"] = str(record["body"])
        if self.target_changed:
            values["target.changed"] = "true"
        return values

    @property
    def passed(self) -> int:
        return sum(1 for test in self.tests if test.status == "passed")

    @property
    def failed(self) -> int:
        return sum(1 for test in self.tests if execution_failed(test.status))

    @property
    def skipped(self) -> int:
        return sum(1 for test in self.tests if test.status == "skipped")

    @property
    def pending(self) -> int:
        return sum(1 for test in self.tests if test.status == "not_run")

    @property
    def other(self) -> int:
        known = {
            "passed",
            "failed",
            "broken",
            "aborted",
            "skipped",
            "not_run",
        }
        return sum(1 for test in self.tests if test.status not in known)

    def pack_path(self, test: Test, filename: str) -> Path | None:
        """Resolved in-run pack file, or None for missing, escaping or excluded paths."""
        if not test.pack_dir or not self.ships(filename):
            return None
        try:
            run_root = self.run_dir.resolve()
            pack_root = (self.run_dir / test.pack_dir).resolve()
            candidate = (pack_root / filename).resolve()
            pack_root.relative_to(run_root)
            candidate.relative_to(pack_root)
        except (OSError, RuntimeError, ValueError):
            return None
        return candidate if candidate.is_file() else None

    def run_file(self, relative: str) -> Path | None:
        """A file inside the run directory, or None for missing or escaping paths."""
        if not relative:
            return None
        try:
            run_root = self.run_dir.resolve()
            candidate = (self.run_dir / relative).resolve()
            candidate.relative_to(run_root)
        except (OSError, RuntimeError, ValueError):
            return None
        return candidate if candidate.is_file() else None

    def ships(self, filename: str) -> bool:
        """Whether the attachment policy lets an export carry this pack file."""
        if self.attachments == "none":
            return False
        return not (self.attachments == "minimal" and filename in _MINIMAL_EXCLUDED)

    def attachment_bytes(self, test: Test, filename: str) -> bytes | None:
        """A pack file as an export should ship it: redacted again with the run's
        policy (text files) or verbatim (images), or None when not shipped."""
        source = self.pack_path(test, filename)
        if source is None:
            return None
        raw = source.read_bytes()
        if source.suffix not in _TEXT_SUFFIXES:
            return raw
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
        cleaned = redact_document_text(text, suffix=source.suffix, policy=self.redaction_policy)
        return raw if cleaned == text else cleaned.encode("utf-8")

    def own_attachments(self, test: Test) -> list[tuple[dict[str, Any], bytes]]:
        """The test's own attachments as an export ships them.

        ``none`` ships nothing, ``minimal`` and ``full`` only text (redacted again with
        the run's policy); a binary file is unredacted, as trace and video are, so only
        an explicit ``raw`` export ships it.
        """
        shipped: list[tuple[dict[str, Any], bytes]] = []
        if self.attachments == "none":
            return shipped
        for entry in test.attachments:
            source = self.run_file(str(entry.get("path", "")))
            if source is None:
                continue
            raw = source.read_bytes()
            if entry.get("redaction") == "redacted":
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                cleaned = redact_document_text(
                    text, suffix=source.suffix, policy=self.redaction_policy
                )
                raw = raw if cleaned == text else cleaned.encode("utf-8")
            elif self.attachments != "raw":
                continue
            shipped.append((entry, raw))
        return shipped

    @classmethod
    def from_directory(cls, run_dir: Path | str) -> LoadedRun:
        """Validate all shards, then reconcile attempts and assurance exactly once."""
        from testence.metrics import load_run, read_raw_run

        root = Path(run_dir)
        if cls is not LoadedRun:
            # Subclasses may override from_events to process the raw rows.
            return cls.from_events(read_raw_run(root), root)
        return cls._from_reconciled(load_run(root), root)

    @classmethod
    def from_events(cls, events: list[dict[str, Any]], run_dir: Path | str = "") -> LoadedRun:
        return cls._from_reconciled(reconcile_events(events), run_dir)

    @classmethod
    def _from_reconciled(
        cls, events: list[dict[str, Any]], run_dir: Path | str, *, for_inspection: bool = False
    ) -> LoadedRun:
        """Project one reconciled ledger. Only inspect may omit export details.

        Keep the complete events and attempt accounting for assurance, profiling
        and negative proof. Never pass the inspection projection to an exporter.
        """
        run = cls(events=events, run_dir=Path(run_dir))
        projections: dict[AttemptKey, _Attempt] = {}
        recent: dict[str, _Attempt] = {}
        owner = RequestOwners().owner

        for doc in events:
            kind = doc.get("kind")
            if kind == "run.start":
                run.run_id = doc.get("run_id") or doc.get("run", run.run_id)
                run.project_id = doc.get("project_id", run.project_id)
                run.schema = doc.get("v", run.schema)
                run.testence_version = doc.get("testence", "")
                run.fingerprint = doc.get("fingerprint") or {}
                if doc.get("allure_naming") in ("allure-pytest", "nodeid"):
                    run.allure_naming = str(doc["allure_naming"])
                if doc.get("allure_parameters") in ("values", "digest"):
                    run.allure_parameters = str(doc["allure_parameters"])
                run.start = run.start or parse_ts(doc.get("ts"))
                continue
            if kind == "target.info":
                record: dict[str, Any] = {
                    key: doc[key]
                    for key in ("path", "status", "fields", "body", "error", "changed")
                    if key in doc
                }
                if doc.get("phase") == "end":
                    run.target_end = record
                else:
                    run.target_start = record
                continue
            if kind == "run.end":
                run.stop = parse_ts(doc.get("ts"))
                run.duration_ms = float(doc.get("duration_ms") or 0.0)
                run.run_status = str(doc.get("run_status") or "unknown")
                run.integrity_errors = [
                    {str(key): str(value) for key, value in item.items()}
                    for item in doc.get("integrity_errors") or ()
                    if isinstance(item, dict)
                ]
                continue

            if kind == "testplan.unresolved":
                run.testplan_unresolved.extend(
                    {str(key): str(value) for key, value in entry.items()}
                    for entry in doc.get("entries") or ()
                    if isinstance(entry, dict)
                )
                continue

            binding = owner(doc)
            raw_test_id = binding.get("test")
            if not raw_test_id:
                continue
            # Interleaved shards often reuse all four immutable strings from
            # test.start. The worker only suggests a candidate. Equal but
            # separately decoded strings still take the normal lookup.
            worker = binding.get("worker")
            current = recent.get(worker) if type(worker) is str else None
            if not (
                current is not None
                and binding.get("attempt_id") is current.test.attempt_id
                and binding.get("case_id") is current.test.case_id
                and binding.get("variant_id") is current.test.variant_id
                and binding.get("project_id") is current.test.project_id
            ):
                identity_key = attempt_coordinates(binding)
                # Only reconciliation may resolve aliases between workers.
                test_id: AttemptKey = identity_key or str(binding.get("nodeid") or raw_test_id)
                current = projections.get(test_id)
                if current is None:
                    test = Test(name=str(binding.get("display_name") or raw_test_id))
                    current = projections[test_id] = _Attempt(test)
                    if identity_key is not None:
                        test.project_id, test.case_id, test.variant_id, test.attempt_id = (
                            identity_key
                        )
                if identity_key is None:
                    # Legacy name-based projections can accumulate partial metadata.
                    test = current.test
                    test.project_id = str(binding.get("project_id") or test.project_id)
                    test.case_id = str(binding.get("case_id") or test.case_id)
                    test.variant_id = str(binding.get("variant_id") or test.variant_id)
                    test.attempt_id = str(binding.get("attempt_id") or test.attempt_id)
                elif type(worker) is str and all(identity_key):
                    if len(recent) >= 64:
                        recent.clear()
                    recent[worker] = current
            test = current.test
            stack = current.stack
            if proof := binding.get("proof_id"):
                test.proof_id = str(proof)
            if isinstance(parameters := binding.get("parameters"), dict):
                current.parameters = parameters

            if kind == "test.start":
                test.name = str(doc.get("display_name") or test.name)
                test.file = doc.get("file") or ""
                test.nodeid = str(doc.get("nodeid") or raw_test_id)
                test.markers = tuple(doc.get("markers") or ())
                test.allure_id = str(doc.get("allure_id") or "")
                if isinstance(doc.get("allure"), dict):
                    test.allure = dict(doc["allure"])
                if isinstance(doc.get("tms"), dict):
                    test.tms = {
                        str(system): tuple(str(value) for value in values)
                        for system, values in doc["tms"].items()
                        if isinstance(values, list)
                    }
                test.owner = str(doc.get("owner") or "")
                test.risk = str(doc.get("risk") or "")
                test.requirements = _links(doc.get("requirements"))
                test.issues = _links(doc.get("issues"))
                plan = doc.get("plan") or {}
                test.plan_id = plan.get("id") or ""
                test.plan_path = plan.get("path") or ""
                test.claim_ids = tuple(doc.get("claims") or ())
                test.start = parse_ts(doc.get("ts"))
            elif kind == "test.phase":
                phase = str(doc.get("phase") or "")
                if phase in {"setup", "teardown"}:
                    stop = parse_ts(doc.get("ts"))
                    duration_ms = float(doc.get("duration_ms") or 0.0)
                    start = stop - timedelta(milliseconds=duration_ms) if stop else None
                    if for_inspection:
                        continue
                    test.fixtures.append(
                        FixturePhase(
                            name=f"pytest {phase}",
                            status=normalize_execution_status(doc.get("status")),
                            duration_ms=duration_ms,
                            start=start,
                            stop=stop,
                            error=str(doc.get("error") or "") or None,
                        )
                    )
            elif kind == "test.end":
                test.name = str(doc.get("display_name") or test.name)
                test.nodeid = str(doc.get("nodeid") or test.nodeid or raw_test_id)
                test.status = normalize_execution_status(doc.get("status"))
                test.assurance = str(doc.get("assurance") or "unverified")
                test.assurance_reasons = tuple(
                    str(reason) for reason in doc.get("assurance_reasons") or ()
                )
                test.phase = doc.get("phase") or ""
                test.duration_ms = float(doc.get("duration_ms") or 0.0)
                test.stop = parse_ts(doc.get("ts"))
                test.error = doc.get("error") or test.error
                test.error_kind = str(doc.get("error_kind") or test.error_kind)
                test.error_trace = str(doc.get("error_trace") or test.error_trace)
                if isinstance(doc.get("recordings"), list):
                    test.recordings = [
                        {str(key): str(value) for key, value in entry.items()}
                        for entry in doc["recordings"]
                        if isinstance(entry, dict) and entry.get("path")
                    ]
                test.screenshot = str(doc.get("screenshot") or test.screenshot)
                if doc.get("pack"):
                    test.pack_dir = doc["pack"]
                if isinstance(doc.get("allure_dynamic"), dict):
                    test.allure = with_dynamic(test.allure, doc["allure_dynamic"])
                    test.allure_id = test.allure_id or next(
                        (
                            str(item["value"])
                            for item in test.allure["labels"]
                            if item.get("name") in ALLURE_ID_LABELS and item.get("value")
                        ),
                        "",
                    )
                test.rerun = doc.get("rerun") is True
                test.flaky = doc.get("flaky") is True
            elif for_inspection and kind in ("step.start", "step.end"):
                # The profiler consumes the original events. Preserve the
                # exporter's conversion errors without building a second tree.
                # parse_ts accepts all strings, mapping invalid ones to None.
                if kind == "step.end":
                    float(doc.get("duration_ms") or 0.0)
                if type(doc.get("ts")) is not str:
                    parse_ts(doc.get("ts"))
            elif kind == "step.start":
                stack.append(
                    Step(
                        step=str(doc.get("step") or ""),
                        intent=doc.get("intent") or "",
                        target=doc.get("target"),
                        start=parse_ts(doc.get("ts")),
                    )
                )
            elif kind == "step.end":
                step = _pop_step(stack, str(doc.get("step") or ""))
                step.status = doc.get("status") or "ok"
                step.duration_ms = float(doc.get("duration_ms") or 0.0)
                step.error = doc.get("error")
                step.stop = parse_ts(doc.get("ts"))
                (stack[-1].substeps if stack else test.steps).append(step)
            elif kind == "api.request":
                # A call is a finished step at the point it happened, inside whatever
                # step was open: a seed in a composite action sits under that action.
                http = _http_step(doc, for_inspection=for_inspection)
                if http is not None:
                    (stack[-1].substeps if stack else test.steps).append(http)
            elif kind == "attachment" and not for_inspection:
                test.attachments.append(
                    {
                        key: doc[key]
                        for key in ("name", "path", "media_type", "redaction")
                        if key in doc
                    }
                )
            elif kind == "oracle" and not for_inspection:
                run_oracle = {k: v for k, v in doc.items() if k not in ("v", "run", "seq", "kind")}
                test.oracles.append(run_oracle)
            elif kind == "pack":
                test.pack_dir = doc.get("dir") or test.pack_dir
                test.pack_sections = doc.get("sections_est_tokens") or {}
                test.error = doc.get("error") or test.error

        # A test's outcome is its final attempt; the attempts that were
        # repeated travel with it, so a count, a CI gate or an exporter that walks
        # ``tests`` sees one result per test and can still show every attempt.
        # Keyed by the worker as well (it prefixes the attempt id): under
        # ``--dist each`` every worker runs the test, and a worker's repeats belong to
        # that worker's final attempt.
        def selection(test: Test) -> tuple[str, str, str, str]:
            return (test.project_id, test.case_id, test.variant_id, test.nodeid)

        # A worker can only have one chain in progress. A switch ends it,
        # even if a later selection has the same sanitized name and variant.
        pending: dict[str, list[Test]] = {}
        for current in projections.values():
            test = current.test
            # Every event can carry this mapping. Materialize it once, including
            # for failed retries and interrupted attempts. An empty dict clears it.
            if current.parameters:
                test.parameters = {str(k): str(v) for k, v in current.parameters.items()}
            if pending or test.rerun:
                worker = test.attempt_id.rsplit("-", 1)[0]
                chain = pending.get(worker)
                if chain and selection(chain[-1]) != selection(test):
                    run.tests.extend(pending.pop(worker))
                if test.rerun:
                    pending.setdefault(worker, []).append(test)
                    continue
                test.reruns.extend(pending.pop(worker, ()))
            run.tests.append(test)
        # A run can end during a repeat. Keep every unfinished attempt.
        for attempts in pending.values():
            run.tests.extend(attempts)
        return run


@dataclass(frozen=True)
class ExportedFile:
    """A pack file an exporter copied next to its report."""

    name: str
    #: Path relative to the exporter's output directory.
    path: str
    media_type: str


def copy_attachments(run: LoadedRun, test: Test, out_dir: Path) -> list[ExportedFile]:
    """Copy a test's shippable evidence under ``out_dir/attachments/<test>/``.

    For exporters that reference files by path (JUnit, CTRF). Everything goes
    through :meth:`LoadedRun.attachment_bytes`, so the attachment policy and the
    export-time redaction apply exactly as they do for Allure — a report must never
    point at the raw pack of a run recorded before a redaction rule existed.
    """
    key = test.proof_id or test.nodeid or test.name
    folder = Path("attachments") / hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    shipped: list[tuple[str, bytes]] = []
    for filename in PACK_FILES:
        content = run.attachment_bytes(test, filename)
        if content is not None:
            shipped.append((filename, content))
    final = run.run_file(test.screenshot) if run.ships("screenshot.png") else None
    if final is not None:
        shipped.append(("final-screenshot.png", final.read_bytes()))
    # Trace and video are unredacted: a trace holds the typed password, headers and
    # bodies. The default full export used to ship them; only an explicit raw one does.
    if run.attachments == "raw":
        for recording in test.recordings:
            source = run.run_file(recording.get("path", ""))
            if source is not None:
                shipped.append((source.name, source.read_bytes()))
    if test.oracles and run.attachments != "none":
        oracles = json.dumps(test.oracles, ensure_ascii=False, indent=1) + "\n"
        shipped.append(("oracles.json", oracles.encode("utf-8")))
    media: dict[str, str] = {}
    for entry, content in run.own_attachments(test):
        filename = f"attached-{Path(str(entry['path'])).name}"
        shipped.append((filename, content))
        media[filename] = str(entry.get("media_type") or "application/octet-stream")
    exported: list[ExportedFile] = []
    for filename, content in shipped:
        target = out_dir / folder / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        exported.append(
            ExportedFile(
                name=filename,
                path=(folder / filename).as_posix(),
                media_type=media.get(filename)
                or MIME_TYPES.get(Path(filename).suffix, "text/plain"),
            )
        )
    return exported


def _links(value: Any) -> tuple[dict[str, str], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(
        {str(key): str(raw) for key, raw in item.items() if key in {"id", "url"}}
        for item in value
        if isinstance(item, dict) and item.get("id")
    )


def _http_step(doc: dict[str, Any], *, for_inspection: bool = False) -> Step | None:
    """An ``api.request`` event as a step: ``GET /api/items/42 → 200``.

    An HTTP error status is an answer, not a failed step — a test may expect a 404 —
    so only a call that got no answer at all (refused, timed out) is a failed step.
    """
    parts = urlsplit(str(doc.get("url") or ""))
    duration_ms = float(doc.get("duration_ms") or 0.0)
    stop = parse_ts(doc.get("ts"))
    start = stop - timedelta(milliseconds=duration_ms) if stop else None
    if for_inspection:
        # URL and time conversions can reject damaged rows even when no
        # exporter needs a rendered HTTP call.
        return None
    method = str(doc.get("method") or "HTTP")
    where = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    error = str(doc["error"]) if doc.get("error") else None
    outcome = error.split(":", 1)[0] if error else str(doc.get("status"))
    return Step(
        step="api.request",
        intent=f"{method} {where} → {outcome}"
        + (f" (last of {doc['attempts']} reads)" if doc.get("attempts") else ""),
        status="failed" if error else "ok",
        duration_ms=duration_ms,
        error=error,
        start=start,
        stop=stop,
        http={
            key: doc[key]
            for key in (
                "method",
                "url",
                "status",
                "error",
                "role",
                "attempts",
                "request",
                "response",
            )
            if key in doc
        },
    )


def _pop_step(stack: list[Step], step_id: str) -> Step:
    """Take the open step this ``step.end`` closes.

    Normally the innermost one. A ledger truncated by a killed process can carry an
    end whose start is missing or out of order — in that case synthesise a step
    instead of dropping the event, because a partial ledger is exactly the situation
    evidence exists for.
    """
    for index in range(len(stack) - 1, -1, -1):
        if stack[index].step == step_id:
            step = stack.pop(index)
            # Anything left open above the closed step is orphaned; attach it as
            # children so no measured work disappears from the report.
            while len(stack) > index:
                step.substeps.insert(0, stack.pop())
            return step
    return Step(step=step_id)
