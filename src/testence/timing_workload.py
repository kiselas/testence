"""Check that a speed comparison exercised the same recorded workload."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from statistics import median
from typing import Any

from .timing_network import NetworkWorkload
from .timing_polling import Polling

Event = dict[str, Any]


def _digest(rows: list[tuple[str, ...]]) -> str:
    payload = json.dumps(sorted(rows), separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _fields(event: Event, *names: str) -> tuple[str, ...]:
    return tuple(str(event.get(name) or "") for name in names)


def _duration(value: Any) -> bool:
    return type(value) in (float, int) and 0 <= value < 1e15


def _p95(samples: list[float]) -> float | None:
    return sorted(samples)[math.ceil(len(samples) * 0.95) - 1] if samples else None


def describe(raw: list[Event], events: list[Event]) -> dict[str, Any]:
    """Keep the original shard ends as well as the reconciled assurance verdicts."""
    issues = set()
    started: Counter[str] = Counter()
    ended: Counter[str] = Counter()
    collected = []
    attempts = []
    pages = []
    starts = []
    variants = []
    revisions = []
    declarations = []
    observations = []
    operations = []
    polling = []
    network = NetworkWorkload()
    per_worker: dict[str, Polling] = defaultdict(Polling)
    checks: Counter[tuple[str, ...]] = Counter()
    ordinals: Counter[tuple[str, ...]] = Counter()
    targets: dict[tuple[str, ...], str] = {}
    verified = required = confirmed = 0
    workers = set()
    for event in raw:
        worker = str(event.get("worker") or "controller")
        workers.add(worker)
        kind = event.get("kind")
        if kind == "run.start":
            started[worker] += 1
        elif kind == "run.end":
            ended[worker] += 1
            if (
                event.get("exit_code") != 0
                or event.get("run_status") != "passed"
                or event.get("collection_errors")
                or event.get("synthetic")
            ):
                issues.add("unsuccessful_run")
            if worker == "controller" and (
                not _duration(event.get("duration_ms")) or not event["duration_ms"]
            ):
                issues.add("missing_wall_time")
        elif kind == "collection.end":
            collected.append((worker, event))
        elif kind in ("ledger.damage", "worker.crash", "testplan.unresolved"):
            issues.add("incomplete_run")
    if any(started[w] != 1 or ended[w] != 1 for w in workers | {"controller"}):
        issues.add("incomplete_shards")
    executors = workers - {"controller"} or {"controller"}
    for e in events:
        kind = e.get("kind")
        if kind in {
            "test.start",
            "test.end",
            "net",
            "test.waits",
            "network.mocked",
            "websocket.gated",
        }:
            network.observe(e)
        if kind == "run.end" and e.get("run_status") != "passed":
            issues.add("unsuccessful_run")
        if kind == "note" and e.get("lifecycle_phase") == "page.create" and e.get("test"):
            if _duration(e.get("duration_ms")) and not e.get("skipped") and not e.get("reused"):
                pages.append(e["duration_ms"])
        elif kind == "step.start" and e.get("test"):
            # Only the start carries the recorded locator for an unbound check.
            key = _fields(e, "project_id", "case_id", "variant_id", "step")
            target = e.get("target")
            if not key[-1] or key in targets or not isinstance(target, (str, type(None))):
                issues.add("invalid_operations")
            targets[key] = target if isinstance(target, str) else ""
        elif kind in ("step.end", "api.request") and e.get("test"):
            # Sequence within a variant matters. Interleaving across workers does not.
            owner = _fields(e, "project_id", "case_id", "variant_id")
            ordinals[owner] += 1
            op = e if kind == "api.request" else e.get("operation")
            method = _fields(op, "method", "dispatch") if isinstance(op, dict) else ("", "")
            if kind == "step.end":
                recorded = targets.pop(owner + _fields(e, "step"), None)
                if recorded is None:
                    issues.add("invalid_operations")
                method += (recorded or "",)
            operations.append(owner + (str(ordinals[owner]), kind) + method)
            if kind == "api.request":
                per_worker[str(e.get("worker"))].request(e)
                if "attempts" in e:
                    polling.append(owner + (kind, str(ordinals[owner]), str(e["attempts"])))
        elif kind == "test.waits" and e.get("test"):
            # Unbound checks can have identical step records. Compare engine
            # counts per variant too, without treating them as proof of a claim.
            by_op = e.get("by_op")
            if not isinstance(by_op, dict):
                issues.add("invalid_operations")
                continue
            owner = _fields(e, "project_id", "case_id", "variant_id")
            for name, stats in by_op.items():
                if not isinstance(name, str):
                    issues.add("invalid_operations")
                    continue
                if not name.startswith("expect_") and name not in (
                    "click",
                    "fill",
                    "click(fast)",
                    "fill(fast)",
                ):
                    continue
                n = stats.get("n") if isinstance(stats, dict) else None
                if type(n) is not int or n < 1:
                    issues.add("invalid_operations")
                else:
                    operations.append(owner + (kind, name, str(n)))
        elif kind == "oracle" and e.get("test") and "observation" in e:
            owner = _fields(e, "project_id", "case_id", "variant_id")
            checks[owner] += 1
            detail = e["observation"]
            per_worker[str(e.get("worker"))].observe(detail)
            n = detail.get("attempts") if isinstance(detail, dict) else None
            polling.append(owner + (kind, str(ordinals[owner]), str(checks[owner]), str(n)))
        elif kind == "assertion":
            observations.append(
                _fields(
                    e,
                    "project_id",
                    "case_id",
                    "variant_id",
                    "claim_id",
                    "assertion_id",
                    "oracle_kind",
                    "outcome",
                )
            )
        elif kind in ("test.start", "test.end"):
            per_worker[str(e.get("worker"))].first = None
            identity = _fields(e, "project_id", "case_id", "variant_id", "nodeid")
            revision = _fields(e, "plan_digest", "test_digest", "policy_digest")
            key = identity + revision + _fields(e, "attempt_id", "worker")
            if kind == "test.start":
                starts.append(key)
                for spec in e.get("assertions") or ():
                    if isinstance(spec, dict):
                        declarations.append(
                            identity
                            + _fields(spec, "id", "claim_id", "oracle")
                            + (str(spec.get("required", True)),)
                        )
                continue
            if e.get("synthetic"):
                issues.add("missing_attempt")
                continue
            variants.append(key)
            revisions.append(identity + revision)
            if not all(identity + revision) or not e.get("attempt_id"):
                issues.add("missing_identity")
            if e.get("rerun"):
                issues.add("repeated_attempt")
            if e.get("status") != "passed":
                issues.add("nonpassing_test")
            if _duration(e.get("duration_ms")):
                attempts.append(e["duration_ms"])
            else:
                issues.add("missing_duration")
            verified += int(e.get("assurance") == "verified")
            required += e.get("required_assertions", 0)
            confirmed += e.get("observed_required_assertions", 0)
            if not e.get("required_assertions"):
                issues.add("unbound_test")
    if targets:
        issues.add("invalid_operations")
    if any(p.invalid_polls or p.invalid_attempts for p in per_worker.values()):
        issues.add("invalid_polling")
    ids = [row[:4] for row in starts]
    nodeids = Counter(row[3] for row in ids)
    if not ids or Counter(starts) != Counter(variants):
        issues.add("unpaired_attempts")
    if len(set(row[:3] for row in ids)) != len(ids) or len(nodeids) != len(ids):
        issues.add("duplicate_test_or_variant")
    if verified != len(ids) or required != confirmed:
        issues.add("assurance_gap")
    if Counter(w for w, _ in collected) != Counter(executors):
        issues.add("incomplete_collection")
    for _, event in collected:
        names = event.get("nodeids")
        if (
            event.get("errors")
            or event.get("selected") != len(ids)
            or not isinstance(names, list)
            or Counter(map(str, names)) != nodeids
        ):
            issues.add("collection_mismatch")
    return {
        "workers": len(executors),
        "attempts": len(ids),
        "verified": verified,
        "required": required,
        "confirmed": confirmed,
        "attempt_p95_ms": _p95(attempts),
        "test_pages": len(pages),
        "page_total_ms": round(sum(pages), 1) if pages else None,
        "page_p50_ms": round(median(pages), 1) if pages else None,
        "page_p95_ms": _p95(pages),
        "variants": _digest(ids),
        "revisions": _digest(revisions),
        "declarations": _digest(declarations),
        "observations": _digest(observations),
        "operations": _digest(operations),
        "polling": _digest(polling),
        "network": _digest(network.rows),
        "browser_writes": network.writes,
        "network_waits": network.waits,
        "network_interventions": network.interventions,
        "issues": sorted(issues | network.issues),
    }


def comparison(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    left, right = before["workload"], after["workload"]
    differences = [
        key
        for key in (
            "workers",
            "variants",
            "revisions",
            "declarations",
            "observations",
            "operations",
            "polling",
            "network",
            "required",
        )
        if key not in left or key not in right or left[key] != right[key]
    ]
    aligned = not (differences or left["issues"] or right["issues"])
    if not all(_duration(row.get("wall_ms")) and row["wall_ms"] > 0 for row in (before, after)):
        aligned = False
        differences.append("wall_ms")
    return {
        "before": left,
        "after": right,
        "differences": differences,
        "wall_change_pct": round(100 * (after["wall_ms"] / before["wall_ms"] - 1), 2)
        if aligned
        else None,
    }


def render_comparison(report: dict[str, Any]) -> list[str]:
    left, right = report["before"], report["after"]

    def counts(row: dict[str, Any]) -> str:
        return (
            f"{row['verified']}/{row['attempts']} verified, "
            f"{row['confirmed']}/{row['required']} required checks, {row['workers']} workers"
        )

    lines = [f"  workload  {counts(left)} -> {counts(right)}"]
    if "network" in left and "network" in right:
        lines.append(
            f"  network   browser writes {left['browser_writes']} -> {right['browser_writes']}, "
            f"waits {left['network_waits']} -> {right['network_waits']}, "
            f"mock/gate events {left['network_interventions']} -> {right['network_interventions']}"
        )
    if report["wall_change_pct"] is None:
        lines.append("  Wall change withheld. Check the recorded workload.")
        for side, reasons in (
            ("before", left["issues"]),
            ("after", right["issues"]),
            ("changed", report["differences"]),
        ):
            if reasons:
                lines.append(f"    {side}  {', '.join(reasons)}")
    else:
        lines.append(
            f"  Wall change {report['wall_change_pct']:+.2f}% for matching recorded checks. "
            "Verify target, environment and reviewed CI results separately."
        )

    def show(value: float | None) -> str:
        return f"{value:.1f} ms" if value is not None else "-"

    if left["test_pages"] or right["test_pages"]:
        lines.append(
            f"  page.create (tests)  x{left['test_pages']} -> x{right['test_pages']}  "
            f"p50 {show(left['page_p50_ms'])} -> {show(right['page_p50_ms'])}  "
            f"p95 {show(left['page_p95_ms'])} -> {show(right['page_p95_ms'])}"
        )
    lines.append(
        f"  attempt p95  {show(left['attempt_p95_ms'])} -> {show(right['attempt_p95_ms'])}"
    )
    return lines
