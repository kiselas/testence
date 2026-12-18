"""Cross-run variation of first attempts under explicitly comparable conditions.

Only execution is measured here. Neither variation nor a retry diagnoses a cause.
Do not pass through arbitrary fingerprints, target responses or manifest data.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from testence import target_info
from testence.evidence.sanitize import REDACTED

Event = dict[str, Any]
Case = tuple[str, str, str]
_KINDS = ("ordinary", "defect", "restored")
_FIELDS = {"kind", "dataset", "build", "control", "page_reuse"}
_REVISIONS = ("test_digest", "plan_digest", "policy_digest")


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key in series manifest")
    return result


def _known(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value.strip().lower() not in ("", "unknown", "unconfigured", "legacy", "null")
        and REDACTED not in value
    )


def _read_manifest(path: Path) -> dict[str, dict[str, str]]:
    doc = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    if (
        not isinstance(doc, dict)
        or set(doc) != {"schema", "runs"}
        or doc["schema"] != "testence/series/1"
        or not isinstance(doc["runs"], dict)
    ):
        raise ValueError("expected a testence/series/1 manifest with a runs object")
    runs: dict[str, dict[str, str]] = doc["runs"]
    for run_id, row in runs.items():
        if (
            not _known(run_id)
            or not isinstance(row, dict)
            or row.keys() - _FIELDS
            or row.get("kind") not in _KINDS
            or row.get("page_reuse", "test") not in ("test", "module")
            or any(
                not _known(v) or not re.fullmatch(r"[a-zA-Z0-9._+-]{1,128}", v)
                for v in row.values()
            )
            or (row["kind"] == "ordinary" and "control" in row)
        ):
            raise ValueError("invalid run conditions in series manifest")
    return runs


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _target(events: list[Event], labels: dict[str, str], reasons: set[str]) -> dict[str, Any]:
    records = [e for e in events if e["kind"] == "target.info"]
    if not records:
        return {"build": labels["build"]} if "build" in labels else {}
    first = [e for e in records if e.get("phase") == "start"]
    last = [e for e in records if e.get("phase") == "end"]
    if len(first) != 1 or len(last) != 1:
        reasons.add("incomplete_target")
    elif last[0].get("changed") or target_info.changed(first[0], last[0]):
        reasons.add("target_changed")
    elif target_info.identity(last[0]) is None:
        reasons.add("unreadable_target")
    # Keep known start fields for diagnostics, even if the run cannot vote.
    if len(first) != 1:
        return {}
    value = target_info.identity(first[0])
    if value is None:
        reasons.add("unreadable_target")
        return {}
    fields = dict(value) if isinstance(value, dict) else {"build": value}
    limit = target_info.FIELD_LIMIT if isinstance(value, dict) else target_info.BODY_LIMIT
    if any(not _known(v) or len(v) >= limit for v in fields.values()):
        reasons.add("unknown_target_fields")
    if "build" in labels and fields.get("build") != labels["build"]:
        reasons.add("conflicting_build")
    return fields


def _conditions(
    events: list[Event], labels: dict[str, str], reasons: set[str]
) -> tuple[str, str | None]:
    starts = [e for e in events if e["kind"] == "run.start"]
    controller = [e for e in starts if e.get("worker", "controller") == "controller"]
    if len(controller) != 1:
        reasons.add("missing_controller")
    start = controller[0] if controller else {}
    fp = start.get("fingerprint")
    if not isinstance(fp, dict):
        fp = {}
    fields = _target(events, labels, reasons)
    target_kind = fields.pop("stability_kind", None)
    dataset = fields.pop("dataset", None)
    if not fields:
        reasons.add("missing_build")
    if dataset and "dataset" in labels and dataset != labels["dataset"]:
        reasons.add("conflicting_dataset")
    dataset = dataset or labels.get("dataset")
    if not _known(dataset):
        reasons.add("missing_dataset")

    control = start.get("control", {})
    if not isinstance(control, dict):
        reasons.add("invalid_control")
        control = {}
    if "control" in start and not _known(control.get("name")):
        reasons.add("invalid_control")
    name = control.get("name")
    if any(e.get("control") != start.get("control") for e in starts):
        reasons.add("conflicting_control")
    kind = "defect" if control else labels.get("kind", target_kind)
    if kind not in _KINDS:
        kind = "unknown"
        reasons.add("missing_kind")
    if (target_kind and target_kind != kind) or labels.get("kind", kind) != kind:
        reasons.add("conflicting_kind")
    if name and labels.get("control", name) != name:
        reasons.add("conflicting_control")
    name = name or labels.get("control")
    if kind == "defect" and not _known(name):
        reasons.add("missing_control")

    for key in ("profile", "browser_channel", "execution_mode"):
        if not _known(fp.get(key)):
            reasons.add("missing_" + key)
    if not isinstance(fp.get("browser_reuse"), bool):
        reasons.add("missing_browser_reuse")
    page = fp.get("page_reuse", labels.get("page_reuse"))
    if page not in ("module", "test"):
        reasons.add("missing_page_reuse")
    if labels.get("page_reuse", page) != page:
        reasons.add("conflicting_page_reuse")
    keys = (
        "profile",
        "browser_channel",
        "browser_reuse",
        "execution_mode",
        "page_reuse",
        "os",
        "python",
        "emulation",
        "headed",
        "attach",
        "auth",
        "base_url",
    )
    environment = {k: fp.get(k) for k in keys}
    if any(
        not isinstance(e.get("fingerprint"), dict)
        or {k: e["fingerprint"].get(k) for k in keys} != environment
        for e in starts
    ):
        reasons.add("conflicting_environment")
    environment["page_reuse"] = page
    signature = [start.get("project_id"), environment, len(starts), fields, dataset, kind, name]
    return kind, None if reasons else _digest(signature)


@dataclass
class _Run:
    run_id: str
    reasons: set[str] = field(default_factory=set)
    execution: Counter[str] = field(default_factory=Counter)
    first: Counter[str] = field(default_factory=Counter)
    excluded: Counter[str] = field(default_factory=Counter)
    observed: set[Case] = field(default_factory=set)
    eligible: dict[Case, tuple[str, str]] = field(default_factory=dict)
    retries: int = 0
    recovered: int = 0
    infrastructure: int = 0
    missing: int = 0
    kind: str = "unknown"
    series: str | None = None

    def collect(self, events: list[Event]) -> None:
        attempts: dict[Case, list[Event]] = defaultdict(list)
        starts = {
            (e.get("worker"), e.get("test"), e.get("attempt_id")): e
            for e in events
            if e["kind"] == "test.start"
        }
        for event in events:
            if event["kind"] != "test.end":
                continue
            status = event["status"]
            self.infrastructure += int(status in ("broken", "aborted"))
            if event.get("rerun"):
                self.retries += 1
            else:
                self.execution[status] += 1
                self.recovered += int(event.get("flaky") is True)
            project = event.get("project_id", "")
            plan = event.get("plan")
            if project == "unconfigured" and isinstance(plan, dict):
                project = plan.get("project_id", "")
            case = (project, event.get("case_id", ""), event.get("variant_id", ""))
            attempts[case].append(event)
        for case, rows in attempts.items():
            first = rows[0]
            self.first[first["status"]] += 1
            if not all(_known(v) for v in case):
                self.excluded["missing_identity"] += 1
                continue
            self.observed.add(case)
            if (
                any(not r.get("rerun") for r in rows[:-1])
                or rows[-1].get("rerun")
                or rows[-1].get("retries", 0) != len(rows) - 1
                or (len(rows) == 1 and first.get("flaky"))
            ):
                self.excluded["ambiguous_attempts"] += 1
                continue
            if first["status"] not in ("passed", "failed") or first.get("synthetic"):
                self.excluded[first["status"]] += 1
                continue
            start = starts.get((first.get("worker"), first.get("test"), first.get("attempt_id")))
            if not start or not _known(first.get("attempt_id")):
                self.excluded["missing_start"] += 1
                continue
            if any(
                start.get(k) != first.get(k)
                for k in ("project_id", "case_id", "variant_id", *_REVISIONS)
            ):
                self.excluded["conflicting_identity"] += 1
                continue
            revisions = [first.get(k) for k in _REVISIONS]
            if not all(_known(v) for v in revisions):
                self.excluded["missing_revision"] += 1
                continue
            self.eligible[case] = (_digest(revisions), first["status"])

    def summary(self) -> Event:
        return {
            "run_id": self.run_id,
            "kind": self.kind,
            "series_id": self.series,
            "reasons": sorted(self.reasons),
            "execution": dict(self.execution),
            "first_attempts": dict(self.first),
            "reruns": self.retries,
            "passed_after_retry": self.recovered,
            "infrastructure_errors": self.infrastructure,
            "excluded_cases": dict(self.excluded),
            "missing_cases": self.missing,
        }


def _rate(compared: int, different: int) -> Event:
    return {
        "compared": compared,
        "different": different,
        "rate": round(different / compared, 4) if compared else None,
    }


def _series(key: str, runs: list[_Run]) -> Event:
    observed = set().union(*(run.observed for run in runs))
    samples: dict[tuple[Case, str], dict[str, str]] = defaultdict(dict)
    for run in runs:
        run.missing = len(observed) - len(run.observed)
        for case, (revision, status) in run.eligible.items():
            samples[case, revision][run.run_id] = status
    changes = []
    compared = 0
    for (case, revision), results in sorted(samples.items()):
        if len(results) < 2:
            continue
        compared += 1
        if len(set(results.values())) > 1:
            changes.append(
                {
                    "project_id": case[0],
                    "case_id": case[1],
                    "variant_id": case[2],
                    "revision": revision,
                    "first_attempts": results,
                }
            )
    return {
        "id": key,
        "kind": runs[0].kind,
        "run_ids": [r.run_id for r in runs],
        **_rate(compared, len(changes)),
        "single_observations": len(samples) - compared,
        "changes": changes,
    }


class Stability:
    """One local source per invocation. Never count the same run twice."""

    def __init__(self, manifest: Path | None) -> None:
        self.labels = _read_manifest(manifest) if manifest else {}
        self.runs: dict[str, _Run] = {}
        self.duplicates: Counter[str] = Counter()

    def add(self, events: list[Event]) -> None:
        end = events[-1] if events else {}
        run_id = str(end.get("run_id") or end.get("run") or "")
        run = _Run(run_id)
        if not _known(run_id):
            run.reasons.add("missing_run_id")
        if (
            end.get("run_status") not in ("passed", "failed")
            or end.get("integrity_errors")
            or end.get("collection_errors")
            or end.get("not_run")
            or end.get("aborted")
        ):
            run.reasons.add("incomplete_run")
        if any(e.get("kind") == "worker.crash" for e in events):
            run.reasons.add("worker_crash")
        run.kind, run.series = _conditions(events, self.labels.get(run_id, {}), run.reasons)
        run.collect(events)
        previous = self.runs.setdefault(run_id, run)
        if previous is not run:
            self.duplicates[run_id] += 1
            if previous != run:
                previous.reasons.add("conflicting_run_id")
                previous.series = None

    def report(self) -> Event:
        if self.labels.keys() - self.runs.keys():
            raise ValueError("series manifest contains an unknown run ID")
        grouped: dict[str, list[_Run]] = defaultdict(list)
        for run in self.runs.values():
            if run.series:
                grouped[run.series].append(run)
        series = [_series(k, rows) for k, rows in grouped.items()]
        ordinary = [s for s in series if s["kind"] == "ordinary"]
        return {
            "schema": "testence/stability/1",
            "ordinary": _rate(
                sum(s["compared"] for s in ordinary), sum(s["different"] for s in ordinary)
            ),
            "series": series,
            "runs": [r.summary() for r in self.runs.values()],
            "duplicate_run_ids": dict(self.duplicates),
            "excluded_runs": dict(
                Counter(reason for r in self.runs.values() for reason in r.reasons)
            ),
        }
