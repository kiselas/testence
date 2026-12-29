"""Check that a speed comparison exercised the same recorded workload."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from operator import itemgetter
from statistics import median
from typing import Any, NamedTuple

from .assurance import strict_step_edge
from .evidence.events import is_count
from .identity import EVIDENCE_SCHEMA
from .timing_bindings import (
    OperationCache,
    binding_digest,
    operation_signature,
    step_context,
    valid_dispatch,
)
from .timing_network import NETWORK_WAITS, NetworkWorkload
from .timing_polling import Polling
from .timing_waits import WaitOutcomes, _sample

Event = dict[str, Any]


# Private projections contain only tuples/lists of scalars that we build.
# Keep circular checks enabled for declarations taken directly from a ledger.
_encode_rows = json.JSONEncoder(check_circular=False, separators=(",", ":")).encode


def _digest(rows: Iterable[tuple[Any, ...]]) -> str:
    payload = _encode_rows(sorted(rows))
    return hashlib.sha256(payload.encode()).hexdigest()


def _owner(event: Event) -> tuple[str, str, str]:
    return (
        str(event.get("project_id") or ""),
        str(event.get("case_id") or ""),
        str(event.get("variant_id") or ""),
    )


_STEP_FIELDS = (
    "project_id",
    "case_id",
    "variant_id",
    "attempt_id",
    "proof_id",
    "nodeid",
    "test",
    "worker",
)
_step_values = itemgetter(*_STEP_FIELDS)
_SUMMARY_EXTRA = ("run_id", "plan_digest", "test_digest", "policy_digest")
_summary_values = itemgetter(*_STEP_FIELDS, *_SUMMARY_EXTRA)
_SUMMARY_TYPES = (str,) * (len(_STEP_FIELDS) + len(_SUMMARY_EXTRA))
_ABSENT = object()


def _step_scope(event: Event) -> tuple[Any, ...]:
    try:
        return _step_values(event)
    except KeyError:
        # Standalone writers can omit proof_id. Explicit null is different.
        return tuple(event.get(k, _ABSENT) for k in _STEP_FIELDS)


def _duration(value: Any) -> bool:
    return type(value) in (float, int) and 0 <= value < 1e15


def _p95(samples: list[float]) -> float | None:
    return sorted(samples)[math.ceil(len(samples) * 0.95) - 1] if samples else None


class _Collection(NamedTuple):
    worker: str
    nodeids: tuple[str, ...] | None


# A lower bound only for exact, paired Playwright dispatches. Custom
# engines and untyped wrappers need not record the same timer names.
_PLAYWRIGHT = "testence.engine.playwright_cdp.PlaywrightCdpEngine"
_TIMERS: dict[str, tuple[str, tuple[str, ...]]] = {
    name: (f"testence.dsl.steps.Actions.{name}", (name,))
    for name in (
        "click",
        "click_with",
        "upload",
        "fill",
        "select",
        "expect_text",
        "expect_visible",
        "expect_hidden",
        "expect_value",
        "expect_table",
    )
}
_TIMERS["expect_together"] = ("testence.dsl.steps.Actions.expect_together", ("observe_together",))
for _button in ("expect_enabled", "expect_disabled"):
    _TIMERS[_button] = (
        f"testence.dsl.steps.Actions.{_button}",
        ("expect_visible", _button, "is_visible"),
    )


def _timer_names(signature: tuple[str, ...]) -> tuple[str, ...]:
    """Derive requirements once per validated signature, never per method alone."""
    method, _, producer, engine, detail, status = signature
    if engine != _PLAYWRIGHT or status != "ok":
        return ()
    spec = _TIMERS.get(method)
    if spec is None or spec[0] != producer:
        return ()
    return ("select_label",) if method == "select" and detail == "label" else spec[1]


@dataclass(slots=True)
class _Attempt:
    scope: tuple[Any, ...]
    steps: dict[str, Event]
    owner: tuple[str, str, str] | None
    contexts: dict[str, int]
    envelope: tuple[Any, ...]
    waits_seen: bool = False
    expected: dict[str, int] = field(default_factory=dict)

    def reconcile_timers(self, groups: Event, gaps: Counter[str]) -> None:
        # Only validated partitions can confirm an engine return. A successful
        # grouped read can still describe a mismatch, so require a match too.
        for name, required in self.expected.items():
            group = groups.get(name)
            confirmed = 0
            if group:
                if name in ("observe_together", "expect_table"):
                    parts, result = group.get("conditions"), "matched"
                else:
                    parts, result = group.get("outcomes"), "ok"
                if parts and (part := parts.get(result)):
                    confirmed = part["n"]
            if confirmed < required:
                gaps[name] += required - confirmed
        # Later steps cannot be covered by an earlier aggregate, even when
        # that aggregate includes extra calls from helpers.
        self.expected.clear()

    def owns(self, event: Event) -> bool:
        try:
            return self.envelope == _summary_values(event)
        except KeyError:
            # Standalone writers can omit proof_id on both edges. Revisions
            # may be absent from their summaries, but never override a start.
            return self.scope == _step_scope(event) and all(
                k not in event or event[k] == self.envelope[i]
                for i, k in enumerate(_SUMMARY_EXTRA, len(_STEP_FIELDS))
            )


class ShardSummary:
    """Observe every original row, including workers with no run boundaries."""

    def __init__(self) -> None:
        self.issues: set[str] = set()
        self.started: Counter[str] = Counter()
        self.ended: Counter[str] = Counter()
        self.collected: list[_Collection] = []
        self.bindings: str | None = None
        self.workers: set[str] = set()

    def observe(self, event: Event) -> None:
        worker = str(event.get("worker") or "controller")
        self.workers.add(worker)
        kind = event.get("kind")
        # An orphan worker still counts, even when it only wrote a note.
        if kind in ("note", "step.start", "step.end", "test.phase", "assertion"):
            return
        if kind == "run.start":
            self.started[worker] += 1
        elif kind == "run.end":
            self.ended[worker] += 1
            if (
                not is_count(event.get("exit_code"), 0)
                or event.get("run_status") != "passed"
                or not is_count(event.get("collection_errors", 0), 0)
                or not is_count(event.get("reruns", 0), 0)
                or not is_count(event.get("deselected", 0))
                or event.get("synthetic")
            ):
                self.issues.add("unsuccessful_run")
            if worker == "controller" and (
                not _duration(event.get("duration_ms")) or not event["duration_ms"]
            ):
                self.issues.add("missing_wall_time")
        elif kind == "collection.end":
            names = event.get("nodeids")
            if not isinstance(names, list) or not all(
                isinstance(n, str) and n.strip() for n in names
            ):
                self.issues.add("invalid_collection_nodeids")
                self.collected.append(_Collection(worker, None))
                return
            if (
                not is_count(event.get("selected"), len(names))
                or not is_count(event.get("errors"), 0)
                or not is_count(event.get("deselected", 0))
            ):
                self.issues.update(("invalid_collection_counts", "collection_mismatch"))
            # Direct writers can omit cases. When supplied, the pytest inventory
            # must describe the same ordered list, including repeated names.
            selected = ""
            if "cases" in event:
                cases = event["cases"]
                if (
                    not isinstance(cases, list)
                    or len(cases) != len(names)
                    or any(
                        not isinstance(case, dict) or case.get("nodeid") != name
                        for case, name in zip(cases, names, strict=True)
                    )
                ):
                    self.issues.update(("invalid_collection_cases", "collection_mismatch"))
                else:
                    try:
                        selected = binding_digest(cases)
                    except (TypeError, ValueError, RecursionError):
                        self.issues.add("invalid_collection_bindings")
            if self.bindings is None:
                self.bindings = selected
            elif self.bindings != selected:
                self.issues.add("collection_binding_mismatch")
            self.collected.append(_Collection(worker, tuple(names)))
        elif kind in ("collection.error", "collection.skip"):
            self.issues.add("incomplete_collection")
        elif kind in ("ledger.damage", "worker.crash", "testplan.unresolved"):
            self.issues.add("incomplete_run")


def _wait_operations(
    owner: tuple[str, str, str],
    event: Event,
    outcomes: WaitOutcomes,
    operations: list[tuple[Any, ...]],
    issues: set[str],
) -> None:
    """Compare counters by original name. Keep private labels inside the digest."""
    groups = event.get("by_op")
    if outcomes.invalid:
        # Legacy direct writers could emit just by_op with plain count/time
        # pairs. Do not recover a broken current summary from its groups.
        if (
            "ops" in event
            or "waited_ms" in event
            or "top" in event
            or not isinstance(groups, dict)
            or not groups
            or any(
                not isinstance(group, dict) or group.keys() != {"n", "ms"} or _sample(group) is None
                for group in groups.values()
            )
        ):
            issues.add("invalid_operations")
            return
    counts: list[tuple[Any, ...]] = []
    for name, group in event["by_op"].items():
        if not isinstance(name, str) or not name.strip():
            issues.add("invalid_operations")
            continue
        if name in NETWORK_WAITS:
            continue
        # The total and failed count fix the successful count. An unpartitioned
        # group cannot stand in for one reporting zero failures.
        parts = group.get("outcomes")
        if parts is None:
            failed = -2 if outcomes.invalid else -1
        elif "unknown" in parts:
            issues.add("unknown_wait_outcome")
            continue
        else:
            failed = parts["failed"]["n"] if "failed" in parts else 0
        row: tuple[Any, ...] = (name, group["n"], failed)
        if name in ("observe_together", "expect_table") and "conditions" in group:
            row += tuple(
                (reason, part["n"]) for reason, part in sorted(group["conditions"].items())
            )
        counts.append(row)
    if counts:
        counts.sort()
        operations.append((*owner, "test.waits", counts))


def describe(raw: list[Event], events: list[Event]) -> dict[str, Any]:
    """Keep the original shard ends as well as the reconciled assurance verdicts."""
    shards = ShardSummary()
    for event in raw:
        shards.observe(event)
    return describe_shards(shards, events)


def describe_shards(
    shards: ShardSummary, events: list[Event], *, _decoded: dict[int, WaitOutcomes] | None = None
) -> dict[str, Any]:
    issues = shards.issues.copy()
    collected = shards.collected
    if any(shards.started[w] != 1 or shards.ended[w] != 1 for w in shards.workers | {"controller"}):
        issues.add("incomplete_shards")
    executors = shards.workers - {"controller"} or {"controller"}
    attempts = []
    pages = []
    starts = []
    variants = []
    revisions = []
    started_cases = []
    completed_cases = []
    declarations = []
    observations = []
    operations: list[tuple[Any, ...]] = []
    paired: dict[tuple[str, ...], tuple[list[tuple[Any, ...]], tuple[str, ...]]] = {}
    cache: OperationCache = {}
    nesting: dict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
    polling: list[tuple[str, ...]] = []
    network = NetworkWorkload()
    timer_gaps: Counter[str] = Counter()
    per_worker: dict[str, Polling] = defaultdict(Polling)
    checks: Counter[tuple[str, ...]] = Counter()
    ordinals: dict[tuple[str, ...], int] = {}
    # One live attempt per worker. Only operation order within the variant
    # enters the fingerprint, never the worker or the run-specific proof ID.
    active: dict[str, _Attempt] = {}
    verified = required = confirmed = 0
    for e in events:
        kind = e.get("kind")
        if kind == "note":
            if (
                e.get("lifecycle_phase") == "page.create"
                and e.get("test")
                and _duration(e.get("duration_ms"))
                and not e.get("skipped")
                and not e.get("reused")
            ):
                pages.append(e["duration_ms"])
            continue
        if kind == "test.phase":
            continue
        if kind == "run.end" and e.get("run_status") != "passed":
            issues.add("unsuccessful_run")
        if kind in ("step.start", "step.end", "api.request"):
            worker = str(e.get("worker"))
            current = active.get(worker)
            if kind == "api.request" and not e.get("test") and current is None:
                # Session setup and teardown are outside the measured attempts.
                continue
            if not e.get("test") or current is None or current.scope != _step_scope(e):
                issues.add("invalid_operations")
                continue
            if kind != "api.request":
                if "weakenings" in e and not strict_step_edge(e):
                    issues.add("non_strict_step")
                step = e.get("step")
                if not isinstance(step, str) or not step:
                    issues.add("invalid_operations")
                    continue
                # Dict insertion order gives both LIFO pairing and constant
                # time detection of an ID already open on this worker.
                steps = current.steps
                if kind == "step.start":
                    target = e.get("target")
                    if step in steps or not isinstance(target, (str, type(None))):
                        issues.add("invalid_operations")
                        continue
                    steps[step] = e
                    continue
                if not steps:
                    issues.add("invalid_operations")
                    continue
                opening, start = steps.popitem()
                if opening != step:
                    issues.add("invalid_operations")
                    continue
            # Sequence within a variant matters. Interleaving across workers does not.
            # The full scope check above includes all three owner fields.
            owner = current.owner or _owner(e)
            ordinal = ordinals.get(owner, 0) + 1
            ordinals[owner] = ordinal
            # Closing order alone cannot distinguish a wrapper from a later
            # sibling. Record only nonzero depths, using the observed stack.
            if current.steps:
                nesting[owner].append((ordinal, len(current.steps)))
            if kind == "api.request":
                operations.append(
                    owner
                    + (str(ordinal), kind, str(e.get("method") or ""), str(e.get("dispatch") or ""))
                )
                per_worker[worker].request(e)
                if "attempts" in e:
                    polling.append(owner + (kind, str(ordinal), str(e["attempts"])))
                continue
            target = start.get("target") or ""
            status = e.get("status")
            if status not in ("ok", "fail"):
                issues.add("invalid_operations")
                continue
            if "operation" not in start:
                # A legacy direct writer can name the method at completion
                # only. Keep its original coordinates separate from pairs.
                method = dispatch = ""
                if "operation" in e:
                    op = e["operation"]
                    if (
                        not isinstance(op, dict)
                        or op.keys() != {"method", "dispatch"}
                        or not isinstance(op["method"], str)
                        or not op["method"].strip()
                        or op["method"] in ("select", "upload", "expect_together")
                        or op["method"].startswith("clock_")
                        or not valid_dispatch(status, op["dispatch"])
                    ):
                        issues.add("invalid_operations")
                        continue
                    method, dispatch = op["method"], op["dispatch"]
                row = owner + (str(ordinal), kind, method, dispatch, target)
                operations.append(row if status == "ok" else row + ("fail",))
                continue
            initial, op = start["operation"], e.get("operation")
            try:
                signature = operation_signature(initial, op, status, cache)
                token = step_context(initial, op) if "browser_context" in initial else None
            except ValueError:
                issues.add("invalid_operations")
                continue
            context = None
            if token is not None:
                # Random IDs change across runs. Compare reuse in step completion order.
                contexts = current.contexts
                context = contexts.setdefault(token, len(contexts))
            group = paired.get(signature)
            if group is None:
                group = paired[signature] = ([], _timer_names(signature))
            positions, names = group
            positions.append(owner + (ordinal, target, context))
            if names:
                # Strictness was checked on both edges above. Fast actions
                # have their own timers and already block the comparison.
                if "non_strict_step" in issues and (start.get("weakenings") or e.get("weakenings")):
                    continue
                expected = current.expected
                for name in names:
                    expected[name] = expected.get(name, 0) + 1
        elif kind in {"test.waits", "net", "network.mocked", "websocket.gated", "assertion"} or (
            kind == "oracle" and "observation" in e
        ):
            worker = str(e.get("worker"))
            current = active.get(worker)
            if current is None or current.owner is None or not current.owns(e):
                if kind == "test.waits":
                    issues.add("invalid_wait_owner")
                    by_op = e.get("by_op")
                    if isinstance(by_op, dict) and not NETWORK_WAITS.isdisjoint(by_op):
                        issues.add("invalid_network_owner")
                elif kind in ("assertion", "oracle"):
                    issues.add(f"invalid_{kind}_owner")
                else:
                    issues.add("invalid_network_owner")
                continue
            owner = current.owner
            if kind == "assertion":
                observations.append(
                    owner
                    + (
                        str(e.get("claim_id") or ""),
                        str(e.get("assertion_id") or ""),
                        str(e.get("oracle_kind") or ""),
                        str(e.get("outcome") or ""),
                    )
                )
            elif kind == "oracle":
                checks[owner] += 1
                detail = e["observation"]
                per_worker[worker].observe(detail)
                n = detail.get("attempts") if isinstance(detail, dict) else None
                polling.append(
                    owner + (kind, str(ordinals.get(owner, 0)), str(checks[owner]), str(n))
                )
            elif kind == "test.waits":
                # The fixture merges secondary engines and browserless API
                # calls before emitting a single top-level wait ledger.
                by_op = e.get("by_op")
                outcomes = WaitOutcomes()
                outcomes.observe(e)
                if _decoded is not None:
                    _decoded[id(e)] = outcomes
                if isinstance(by_op, dict) and not NETWORK_WAITS.isdisjoint(by_op):
                    network.observe(e, owner, waits=outcomes)
                if current.waits_seen:
                    issues.add("duplicate_wait_summary")
                    continue
                current.waits_seen = True
                _wait_operations(owner, e, outcomes, operations, issues)
                if current.expected:
                    current.reconcile_timers({} if outcomes.invalid else e["by_op"], timer_gaps)
            else:
                network.observe(e, owner)
        elif kind in ("test.start", "test.end"):
            worker = str(e.get("worker"))
            per_worker[worker].first = None
            nodeid = e.get("nodeid")
            if not isinstance(nodeid, str) or not nodeid.strip():
                issues.add("missing_identity")
            owner = _owner(e)
            identity = owner + (str(nodeid or ""),)
            revision = (
                str(e.get("plan_digest") or ""),
                str(e.get("test_digest") or ""),
                str(e.get("policy_digest") or ""),
            )
            key = identity + revision + (str(e.get("attempt_id") or ""), str(e.get("worker") or ""))
            if kind == "test.start":
                # Names alone are valid for direct writers. A current pytest
                # start is identifiable even when every worker lost its cases.
                if (
                    not shards.bindings
                    and e.get("v") == EVIDENCE_SCHEMA
                    and not e.get("source_schema")
                    and (
                        ("file" in e and "code" in e and "nodeid" in e)
                        or str(e.get("attempt_id")).startswith(f"attempt-{worker}-")
                    )
                ):
                    issues.add("missing_collection_bindings")
                try:
                    envelope = _summary_values(e)
                except KeyError:
                    envelope = _step_scope(e) + tuple(e.get(k, _ABSENT) for k in _SUMMARY_EXTRA)
                scope = envelope[: len(_STEP_FIELDS)]
                # The standard writer supplies a full tuple of plain JSON
                # strings. Keep the missing-field rules for partial writers.
                valid_scope = tuple(map(type, envelope)) == _SUMMARY_TYPES or all(
                    v is _ABSENT or isinstance(v, str) for v in envelope
                )
                if worker in active or not valid_scope:
                    issues.add("invalid_operations")
                # Invalid JSON types can compare equal (True == 1) while
                # producing distinct diagnostics. Keep their original values.
                # Check once per attempt. Missing metadata stays distinct from
                # an explicit null, including in the partial-envelope path.
                valid_owner = (
                    valid_scope
                    and all(owner)
                    and bool(e.get("test", "").strip())
                    and ("proof_id" not in e or bool(e["proof_id"].strip()))
                )
                active[worker] = _Attempt(scope, {}, owner if valid_owner else None, {}, envelope)
                starts.append(key)
                started_cases.append(e)
                specs = e.get("assertions", [])
                if not isinstance(specs, list):
                    issues.add("invalid_attempt_binding")
                    continue
                for spec in specs:
                    if isinstance(spec, dict):
                        declarations.append(
                            identity
                            + (
                                str(spec.get("id") or ""),
                                str(spec.get("claim_id") or ""),
                                str(spec.get("oracle") or ""),
                                str(spec.get("required", True)),
                            )
                        )
                    else:
                        issues.add("invalid_attempt_binding")
                continue
            current = active.pop(worker, None)
            if current is None or current.steps or current.scope != _step_scope(e):
                issues.add("invalid_operations")
            elif current.expected:
                timer_gaps.update(current.expected)
            if e.get("synthetic"):
                issues.add("missing_attempt")
                continue
            variants.append(key)
            completed_cases.append(e)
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
    if active:
        issues.add("invalid_operations")
    if timer_gaps:
        issues.add("unconfirmed_engine_timings")
    stamp = ""
    try:
        stamp = binding_digest(started_cases)
        if stamp != binding_digest(completed_cases):
            issues.add("attempt_binding_mismatch")
        if shards.bindings and shards.bindings != stamp:
            issues.add("collection_binding_mismatch")
    except (TypeError, ValueError, RecursionError):
        issues.add("invalid_attempt_binding")
    if any(p.invalid_polls or p.invalid_attempts for p in per_worker.values()):
        issues.add("invalid_polling")
    ids = [row[:4] for row in starts]
    nodeids = Counter(row[3] for row in ids)
    if not ids or (starts != variants and Counter(starts) != Counter(variants)):
        issues.add("unpaired_attempts")
    if len(set(row[:3] for row in ids)) != len(ids) or len(nodeids) != len(ids):
        issues.add("duplicate_test_or_variant")
    if verified != len(ids) or required != confirmed:
        issues.add("assurance_gap")
    if Counter(c.worker for c in collected) != Counter(executors):
        issues.add("incomplete_collection")
    # xdist usually repeats the same selection on every worker. Count
    # each distinct order once, still comparing multiplicity with starts.
    for selection in {c.nodeids for c in collected}:
        if selection is None or Counter(selection) != nodeids:
            issues.add("collection_mismatch")
    # Encode long producer and engine names once per distinct signature.
    # Ordered variant positions include intervening API and untyped steps.
    for signature, (positions, _) in paired.items():
        positions.sort()
        operations.append(("", "", "", "paired", *signature, positions))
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
        "bindings": _digest([(bool(shards.bindings), stamp)]),
        "declarations": _digest(declarations),
        "observations": _digest(observations),
        "operations": _digest(operations),
        "nesting": _digest(nesting.items()),
        "polling": _digest(polling),
        "network": _digest(network.rows),
        "browser_writes": network.writes,
        "network_waits": network.waits,
        "network_interventions": network.interventions,
        **({"engine_timing_gaps": dict(sorted(timer_gaps.items()))} if timer_gaps else {}),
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
            "bindings",
            "declarations",
            "observations",
            "operations",
            "nesting",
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
        for side, workload in (("before", left), ("after", right)):
            if gaps := workload.get("engine_timing_gaps"):
                detail = ", ".join(f"{name} x{n}" for name, n in gaps.items())
                lines.append(f"    {side}  unconfirmed engine timings: {detail}")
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
