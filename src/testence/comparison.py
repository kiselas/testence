"""Directional diagnostics over two reconciled, plan-bound replays."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .assurance import ASSERTION_ORACLES, UI_CHECKS
from .metrics import load_run

Doc = dict[str, Any]
Key = tuple[str, str]


class ComparisonError(ValueError):
    """The input cannot be compared without guessing at coverage."""


@dataclass
class _Check:
    oracle: str
    required: bool
    outcome: str | None = None
    expected: str = field(default="", repr=False)
    event_id: str = ""
    ui_check: tuple[str, str, int | None] | None = None
    ui_position: tuple[int, int] | None = None

    def describe(self) -> Doc:
        return {"oracle": self.oracle, "required": self.required, "outcome": self.outcome}


@dataclass
class _Variant:
    status: str
    digests: dict[str, str]
    checks: dict[Key, _Check]
    first: Key | None = None
    failed_steps: dict[str, str] | None = None
    actions: list[tuple[Any, ...]] = field(default_factory=list, repr=False)

    def failure(self) -> Doc | None:
        if self.first is None:
            return None
        check = self.checks[self.first]
        return dict(
            claim_id=self.first[0],
            assertion_id=self.first[1],
            oracle=check.oracle,
            event_id=check.event_id,
        )


@dataclass
class _Replay:
    run_id: str
    project_id: str
    variants: dict[Key, _Variant]

    def summary(self) -> Doc:
        required = [
            check for v in self.variants.values() for check in v.checks.values() if check.required
        ]
        return dict(
            run_id=self.run_id,
            variants=len(self.variants),
            failed=sum(v.status == "failed" for v in self.variants.values()),
            required=len(required),
            observed=sum(c.outcome is not None for c in required),
        )


def _id(doc: Doc, key: str) -> str:
    value = doc.get(key)
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ComparisonError(f"missing or invalid {key}")
    return value


_DIGESTS = ("plan_digest", "test_digest", "policy_digest")
_BINDING = ("worker", "test", "attempt_id", "proof_id", *_DIGESTS)
_STEP_BINDING = ("project_id", "run_id", *_BINDING)


@dataclass
class _UiPath:
    """Local step IDs pair boundaries. Only comparable operation facts survive."""

    owner: Doc = field(repr=False)
    contexts: dict[str, int] = field(default_factory=dict)
    opened: dict[str, tuple[Doc, int, list[str]]] = field(default_factory=dict, repr=False)
    started: int = 0
    actions: list[tuple[Any, ...]] = field(default_factory=list, repr=False)
    checks: dict[str, tuple[str, str, int | None, int, int]] = field(default_factory=dict)

    def context(self, operation: Doc) -> int | None:
        token = operation.get("browser_context")
        if token is None:
            return None
        return self.contexts.setdefault(_id(operation, "browser_context"), len(self.contexts))

    def step(self, event: Doc) -> None:
        op = event.get("operation")
        if not isinstance(op, dict):
            return
        method = _id(op, "method")
        action = method in ("click", "click_with", "fill", "select")
        if not action and method not in UI_CHECKS and method != "expect_together":
            return
        if any(event.get(k) != self.owner.get(k) for k in _STEP_BINDING):
            raise ComparisonError("inconsistent UI attempt binding")
        key = _id(event, "step")
        if event["kind"] == "step.start":
            if key in self.opened:
                raise ComparisonError("ambiguous UI step")
            # Compare both edges of an observation. A gesture that overlaps a
            # check is neither fully before that check nor fully after it.
            self.opened[key] = (event, self.started if action else len(self.actions), [])
            if action:
                self.started += 1
            return
        opened = self.opened.pop(key, None)
        if opened is None or opened[0].get("operation") != {**op, "dispatch": "not_called"}:
            raise ComparisonError("inconsistent UI step")
        start, position, ids = opened
        if action:
            self.actions.append(
                (
                    position,
                    method,
                    start.get("target"),
                    op.get("by"),
                    op.get("producer"),
                    op.get("engine_type"),
                    self.context(op),
                    op.get("dispatch"),
                    event.get("status"),
                    start.get("weakenings"),
                    event.get("weakenings", []),
                )
            )
        else:
            for aid in ids:
                self.checks[aid] = (
                    method,
                    op["engine_type"],
                    self.context(op),
                    position,
                    self.started,
                )

    def observation(self, event: Doc) -> None:
        if event.get("oracle_kind") != "ui":
            return
        opened = self.opened.get(_id(event, "step"))
        if opened is None:
            raise ComparisonError("missing bound UI step")
        opened[2].append(_id(event, "assertion_id"))

    def apply(self, variant: _Variant) -> None:
        if self.opened:
            raise ComparisonError("unfinished UI step")
        variant.actions = self.actions
        for (_, aid), check in variant.checks.items():
            if aid in self.checks:
                method, engine, context, prior, following = self.checks[aid]
                check.ui_check = (method, engine, context)
                check.ui_position = prior, following


def _variant(start: Doc, observations: list[Doc], end: Doc) -> _Variant:
    if (end["status"], end["assurance"]) not in {("passed", "verified"), ("failed", "violated")}:
        raise ComparisonError("requires verified passes or violated failures")
    if not start.get("assertions") or start["assertions"] != end.get("assertions"):
        raise ComparisonError("missing or inconsistent assertion inventory")
    for key in _BINDING:
        value = _id(start, key)
        if end.get(key) != value or any(e.get(key) != value for e in observations):
            raise ComparisonError(f"inconsistent {key}")
    checks: dict[Key, _Check] = {}
    seen: set[str] = set()
    for spec in start["assertions"]:
        aid = _id(spec, "id")
        required = spec.get("required", True)
        oracle = _id(spec, "oracle")
        if aid in seen or type(required) is not bool or oracle not in ASSERTION_ORACLES:
            raise ComparisonError("duplicate or invalid assertion declaration")
        seen.add(aid)
        checks[_id(spec, "claim_id"), aid] = _Check(oracle, required)
    if not any(check.required for check in checks.values()):
        raise ComparisonError("no required assertions")
    result = _Variant(end["status"], {k: start[k] for k in _DIGESTS}, checks)
    # seq is local to the worker. Compare IDs across runs, never event numbers.
    seq = start["seq"]
    for event in sorted(observations, key=lambda e: e["seq"]):
        proof = _id(event, "claim_id"), _id(event, "assertion_id")
        check = checks.get(proof)
        if (
            not check
            or check.outcome is not None
            or event["oracle_kind"] != check.oracle
            or event["outcome"] not in ("passed", "failed")
            or not seq < event["seq"] < end["seq"]
        ):
            raise ComparisonError("ambiguous or incomplete assertion")
        seq = event["seq"]
        check.outcome = event["outcome"]
        check.event_id = _id(event, "event_id")
        check.expected = json.dumps(event["expected"], sort_keys=True, allow_nan=False)
        if result.first is None and check.outcome == "failed":
            result.first = proof
    return result


def _remember_step(
    event: Doc, pending: dict[Key, tuple[Doc, list[Doc]]], steps: dict[Key, tuple[int, int]]
) -> None:
    case, variant = event.get("case_id"), event.get("variant_id")
    if not isinstance(case, str) or not isinstance(variant, str):
        return
    key = case, variant
    if key not in pending:
        return
    start = pending[key][0]
    seq = event.get("seq")
    if (
        type(seq) is int
        and start["seq"] < seq
        and all(event.get(k) == start.get(k) for k in ("project_id", "run_id", *_BINDING))
        and event.get("event_id") == f"{start['worker']}:{seq}"
    ):
        first, last = steps.get(key, (seq, seq))
        steps[key] = (min(first, seq), max(last, seq))


def _snapshot(events: list[Doc]) -> _Replay:
    end = events[-1]
    if (
        end.get("integrity_errors")
        or end.get("run_status") not in ("passed", "failed")
        or any(end.get(k) for k in ("collection_errors", "deselected", "reruns"))
    ):
        raise ComparisonError("incomplete or damaged run, deselection or reruns")
    run = _Replay(_id(end, "run_id"), _id(end, "project_id"), {})
    pending: dict[Key, tuple[Doc, list[Doc]]] = {}
    paths: dict[Key, _UiPath] = {}
    steps: dict[Key, tuple[int, int]] = {}
    workers: set[str] = set()
    for event in events:
        kind = event["kind"]
        if kind in ("step.start", "step.end"):
            if event.get("operation") is not None:
                path = paths.get((_id(event, "case_id"), _id(event, "variant_id")))
                if path is None:
                    raise ComparisonError("UI step outside its attempt")
                path.step(event)
            # Only a pointer for triage. No error, label or target from the step.
            if kind == "step.end" and event.get("status") == "fail":
                _remember_step(event, pending, steps)
            continue
        if kind in (
            "collection.error",
            "collection.skip",
            "collection.deselected",
            "worker.crash",
            "testplan.unresolved",
        ):
            raise ComparisonError("incomplete collection or worker failure")
        if kind not in ("run.start", "test.start", "assertion", "test.end"):
            continue
        if event.get("project_id") != run.project_id or event.get("run_id") != run.run_id:
            raise ComparisonError("inconsistent run identity")
        if kind == "run.start":
            worker = _id(event, "worker")
            if event.get("control") is not None or worker in workers:
                raise ComparisonError("control or duplicate run start")
            workers.add(worker)
            continue
        key = _id(event, "case_id"), _id(event, "variant_id")
        if kind == "test.start":
            if key in pending or key in run.variants:
                raise ComparisonError("repeated case and variant")
            pending[key] = (event, [])
            paths[key] = _UiPath(event)
        elif key not in pending:
            raise ComparisonError("missing test start or late observation")
        elif kind == "assertion":
            pending[key][1].append(event)
            paths[key].observation(event)
        else:
            result = _variant(*pending.pop(key), event)
            paths.pop(key).apply(result)
            bounds = steps.pop(key, None)
            if bounds and bounds[1] < event["seq"]:
                worker = event["worker"]
                result.failed_steps = {
                    "first": f"{worker}:{bounds[0]}",
                    "last": f"{worker}:{bounds[1]}",
                }
            run.variants[key] = result
    if pending or not run.variants or "controller" not in workers:
        raise ComparisonError("empty or incomplete replay")
    if (end["run_status"] == "failed") != any(
        variant.status == "failed" for variant in run.variants.values()
    ):
        raise ComparisonError("run status disagrees with variant outcomes")
    return run


def _read(path: Path, side: str) -> _Replay:
    try:
        return _snapshot(load_run(path))
    except ComparisonError as exc:
        raise ComparisonError(f"{side}: {exc}") from exc
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as exc:
        # Don't forward raw parser errors or ledger values to shared output.
        raise ComparisonError(f"{side}: unreadable or malformed replay") from exc


def _reasons(old: _Check | None, new: _Check | None) -> list[str]:
    if not old or not new:
        return ["declaration_added" if new else "declaration_removed"]
    reasons = []
    if old.required != new.required:
        reasons.append("required_changed")
    if old.oracle != new.oracle:
        reasons.append("oracle_changed")
    if old.outcome and new.outcome:
        if old.outcome != new.outcome:
            reasons.append("outcome_changed")
        if old.expected != new.expected:
            reasons.append("expected_changed")
    elif old.outcome != new.outcome:
        if old.required and new.required:
            reasons.append("lost_required" if old.outcome else "restored_required")
        else:
            reasons.append("observation_removed" if old.outcome else "observation_added")
    return reasons


def compare_runs(baseline: Path, current: Path) -> Doc:
    """Keep only a compact projection of the first ledger while reading the second."""
    return _compare_replays(_read(baseline, "baseline"), _read(current, "current"))


def _compare_replays(before: _Replay, after: _Replay) -> Doc:
    if before.project_id != after.project_id:
        raise ComparisonError("different projects")
    changes = []
    counts: Counter[str] = Counter()
    for key in sorted(before.variants.keys() | after.variants.keys()):
        old, new = before.variants.get(key), after.variants.get(key)
        row: Doc = dict(
            case_id=key[0],
            variant_id=key[1],
            before=old.status if old else None,
            after=new.status if new else None,
        )
        if not old or not new:
            reasons = ["variant_added" if new else "variant_removed"]
        else:
            reasons = [k + "_changed" for k in _DIGESTS if old.digests[k] != new.digests[k]]
            if old.status != new.status:
                reasons.append("status_changed")
            same_actions = old.actions == new.actions
            if not same_actions:
                reasons.append("ui_actions_changed")
            if old.first != new.first:
                reasons.append("first_failure_changed")
                row["first_failure"] = {"before": old.failure(), "after": new.failure()}
            checks = []
            for proof in sorted(old.checks.keys() | new.checks.keys()):
                left, right = old.checks.get(proof), new.checks.get(proof)
                delta = _reasons(left, right)
                if left and right and left.ui_check and right.ui_check:
                    if left.ui_check != right.ui_check:
                        delta.append("ui_check_changed")
                    if same_actions and left.ui_position != right.ui_position:
                        delta.append("ui_action_position_changed")
                if delta:
                    counts.update(delta)
                    checks.append(
                        dict(
                            claim_id=proof[0],
                            assertion_id=proof[1],
                            reasons=delta,
                            before=left.describe() if left else None,
                            after=right.describe() if right else None,
                        )
                    )
            if checks:
                row["assertions"] = checks
        if reasons or "assertions" in row:
            if (old and old.failed_steps) or (new and new.failed_steps):
                row["failed_steps"] = {
                    "before": old.failed_steps if old else None,
                    "after": new.failed_steps if new else None,
                }
            counts.update(reasons)
            changes.append({**row, "reasons": reasons})
    return dict(
        diagnostic_only=True,
        project_id=before.project_id,
        baseline=before.summary(),
        current=after.summary(),
        counts=dict(counts),
        changes=changes,
    )


def _failure(item: Doc | None) -> str:
    return f"{item['assertion_id']} ({item['oracle']}, {item['event_id']})" if item else "-"


def _description(item: Doc | None) -> str:
    if not item:
        return "undeclared"
    requirement = "required" if item["required"] else "optional"
    return f"{item['oracle']} {requirement} {item['outcome'] or 'missing'}"


def render_comparison(report: Doc) -> str:
    lines = ["Assertion comparison (diagnostic only)"]
    for side in ("baseline", "current"):
        run = report[side]
        lines.append(
            f"{side} {run['run_id']}: {run['failed']}/{run['variants']} failed, "
            f"{run['observed']}/{run['required']} required observed"
        )
    lines.append(", ".join(f"{k}={v}" for k, v in sorted(report["counts"].items())) or "No changes")
    for row in report["changes"]:
        lines.append(
            f"{row['case_id']} [{row['variant_id']}] {row['before'] or '-'} -> "
            f"{row['after'] or '-'} " + ", ".join(row["reasons"])
        )
        if first := row.get("first_failure"):
            lines.append(
                f"  first failed assertion: {_failure(first['before'])} -> {_failure(first['after'])}"
            )
        for side, steps in row.get("failed_steps", {}).items():
            if steps:
                first_id, last_id = steps["first"], steps["last"]
                label = first_id if first_id == last_id else f"first {first_id}, last {last_id}"
                lines.append(f"  {side} failed steps ({label})")
        for item in row.get("assertions", []):
            lines.append(
                f"  {item['claim_id']} / {item['assertion_id']} "
                f"({_description(item['before'])} -> {_description(item['after'])}) "
                + ", ".join(item["reasons"])
            )
    return "\n".join(lines)
