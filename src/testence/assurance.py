"""Proof assurance is evaluated independently from pytest execution outcome."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from operator import itemgetter
from typing import Any, NamedTuple

ASSURANCE_STATUSES = frozenset({"verified", "violated", "inconclusive", "unverified"})
ASSERTION_OUTCOMES = frozenset({"passed", "failed", "inconclusive"})
ASSERTION_ORACLES = frozenset({"ui", "network", "api", "a11y", "visual", "custom"})
ASSURANCE_POLICY_SCHEMA = "testence/assurance-policy/1"

_PREVIOUS_POLICY = {
    "schema": ASSURANCE_POLICY_SCHEMA,
    "required_assertions": "all",
    "duplicate_assertions": "unverified",
    "missing_assertions": "unverified",
    "optional_assertions_in_denominator": False,
}


def _digest(policy: dict[str, Any]) -> str:
    data = json.dumps(policy, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


_PREVIOUS_DIGEST = _digest(_PREVIOUS_POLICY)
DEFAULT_POLICY = {**_PREVIOUS_POLICY, "ui_proof": "bound-check-step"}
POLICY_DIGEST = _digest(DEFAULT_POLICY)

# An absent or unknown method cannot establish that the client only read state.
UI_READ_METHODS = ("GET", "HEAD", "OPTIONS")
UI_CHECKS = frozenset(
    {
        "expect_text",
        "expect_table",
        "expect_value",
        "expect_visible",
        "expect_enabled",
        "expect_disabled",
        "expect_screenshot",
    }
)


_ATTEMPT_IDENTITY = (
    "worker",
    "test",
    "proof_id",
    "case_id",
    "project_id",
    "run_id",
    "attempt_id",
    "variant_id",
)
_DIGEST_FIELDS = (
    "plan_digest",
    "test_digest",
    "policy_digest",
)
_STRING_IDENTITY = (*_ATTEMPT_IDENTITY, *_DIGEST_FIELDS)
_IDENTITY = (*_STRING_IDENTITY, "parameters")
_identity_values = itemgetter(*_IDENTITY)
_MISSING = object()


def _scope_error(event: dict[str, Any]) -> str | None:
    # Validate the anchor once. Equal JSON values can otherwise have different
    # types, e.g. worker=1 and worker=true or {"n": 1} and {"n": true}.
    for key in _STRING_IDENTITY:
        if not isinstance(event.get(key, ""), str):
            return f"invalid attempt identity: {key}"
    if "attempt" in event and type(event["attempt"]) not in (int, str):
        return "invalid attempt identity: attempt"
    # Old standalone writers omitted this field. Explicit null is not omission.
    parameters = event.get("parameters", _MISSING)
    if parameters is _MISSING:
        return None
    if not isinstance(parameters, dict) or (
        parameters
        and any(not isinstance(k, str) or not isinstance(v, str) for k, v in parameters.items())
    ):
        return "invalid attempt parameters"
    return None


def attempt_scope(event: dict[str, Any]) -> tuple[Any, ...]:
    """Return all identity fields shared by a check and its linked observations."""
    # Current writers emit all fields. Sparse historical rows still compare
    # field by field, including absent values.
    attempt = None
    if "attempt" in event:
        # Legacy ordinal or name, without Python's int/bool/float aliases.
        value = event["attempt"]
        attempt = type(value), value
    try:
        return attempt, _identity_values(event)
    except KeyError:
        return attempt, tuple(event.get(k, _MISSING) for k in _IDENTITY)


def clock_steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return matched clock starts for one attempt, or reject incomplete dispatch.

    An empty result only means no recorded DSL clock calls. Native time changes,
    old writers and the expected context/order are outside this check.
    """
    completed: list[dict[str, Any]] = []
    pending = None
    scope = None
    seen: set[str] = set()
    for event in events:
        op = event.get("operation")
        kind = event.get("kind")
        if pending is not None and kind in {"step.start", "test.start", "test.end", "assertion"}:
            raise ValueError("Interrupted clock step")
        if kind not in {"step.start", "step.end"}:
            continue
        if pending is not None and not isinstance(op, dict):
            raise ValueError("Missing clock completion")
        if not isinstance(op, dict):
            continue
        method = op.get("method")
        if (
            pending is None
            and not str(method).startswith("clock_")
            and not str(op.get("producer")).startswith("testence.dsl.steps.Clock.")
        ):
            continue
        step = event.get("step")
        if not isinstance(step, str) or not step:
            raise ValueError("Missing clock step id")
        if kind == "step.start":
            if step in seen:
                raise ValueError("Duplicate clock step")
            if scope is None:
                if error := _scope_error(event):
                    raise ValueError(error)
                scope = attempt_scope(event)
            elif attempt_scope(event) != scope:
                raise ValueError("Mixed clock attempts")
            pending = event
            seen.add(step)
            continue
        if (
            pending is None
            or pending.get("step") != step
            or attempt_scope(event) != scope
            or pending.get("operation") != {**op, "dispatch": "not_called"}
            or op.get("dispatch") != "returned"
            or event.get("status") != "ok"
        ):
            raise ValueError("Clock step did not complete with matching identity")
        _check_clock_operation(pending["operation"])
        _check_clock_operation(op)
        completed.append(pending)
        pending = None
    if pending is not None:
        raise ValueError("Unfinished clock step")
    return completed


def _check_clock_operation(op: dict[str, Any]) -> None:
    method = op.get("method")
    if (
        not isinstance(method, str)
        or op.get("producer") != f"testence.dsl.steps.Clock.{method.removeprefix('clock_')}"
        or any(
            not isinstance(op.get(k), str) or not op[k] for k in ("engine_type", "browser_context")
        )
    ):
        raise ValueError("Invalid clock operation")
    fields = {"producer", "method", "engine_type", "browser_context", "dispatch"}
    if method in {"clock_fast_forward", "clock_run_for"}:
        ticks = op.get("ticks")
        if not (
            (isinstance(ticks, int) and not isinstance(ticks, bool) and ticks >= 0)
            or (isinstance(ticks, str) and re.fullmatch(r"[0-9]{1,2}(?::[0-9]{2}){0,2}", ticks))
        ):
            raise ValueError("Invalid clock ticks")
        fields.add("ticks")
    elif method == "clock_install":
        if not isinstance(op.get("preset"), bool):
            raise ValueError("Missing clock preset flag")
        fields.add("preset")
    elif method not in {"clock_pause_at", "clock_resume", "clock_set_fixed_time"}:
        raise ValueError("Unknown clock method")
    if set(op) != fields:
        raise ValueError("Unexpected clock metadata")


def _row_proof(
    start: dict[str, Any],
    end: dict[str, Any],
    checks: list[dict[str, Any]],
    declarations: dict[str, dict[str, Any]],
    *,
    single_attempt: bool,
    rejected: dict[str, str] | None,
) -> bool:
    from .together import document_root, expected_ui, observed_ui, result_conflict

    op = end["operation"]
    group = op.get("together")
    row = start.get("target")
    if (
        not isinstance(group, str)
        or not group
        or not isinstance(row, str)
        or not row
        or op.get("producer") != "testence.dsl.steps.Actions.expect_together"
        or not isinstance(op.get("browser_context"), str)
        or not op["browser_context"]
        or not isinstance(op.get("engine_type"), str)
        or not op["engine_type"]
        or start.get("operation") != {**op, "dispatch": "not_called"}
        or not isinstance(start.get("step"), str)
        or not start["step"]
        or any(e.get("step") != start["step"] for e in (*checks, end))
    ):
        return False
    if not single_attempt:
        scope = attempt_scope(start)
        if _scope_error(start) or any(attempt_scope(e) != scope for e in (*checks, end)):
            return False
    fields = [
        a
        for a in declarations.values()
        if isinstance(a.get("simultaneous"), dict) and a["simultaneous"].get("together") == group
    ]
    if len(fields) != len(checks) or not 2 <= len(fields) <= 8:
        return False
    owner = fields[0].get("claim_id")
    if not isinstance(owner, str) or not owner.strip():
        return False
    try:
        root = document_root([(spec["simultaneous"], spec.get("expected")) for spec in fields])
    except ValueError:
        return False
    if root and row != f"css={root!r}":
        return False
    raised = op.get("dispatch") == "raised"
    if not raised and op.get("dispatch") != "returned":
        return False
    for spec, event in zip(fields, checks, strict=True):
        rule = spec["simultaneous"]
        method, target = rule.get("check"), rule.get("target")
        if (
            method not in ("expect_text", "expect_enabled", "expect_disabled", "expect_count")
            or (method == "expect_count" and spec.get("expected") != "1")
            or not isinstance(target, str)
            or (root is None and not target.endswith(f" within=({row})"))
            or event.get("assertion_id") != spec.get("id")
            or spec.get("claim_id") != owner
            or event.get("claim_id") != spec.get("claim_id")
            or event.get("oracle_kind") != "ui"
            or spec.get("oracle") != "ui"
            or spec.get("required") is not True
        ):
            return False
        expected = expected_ui(group, method, target, spec.get("expected"))
        if not _same_row_values(event.get("expected"), expected):
            return False
        outcome = event.get("outcome")
        if raised:
            if outcome != "inconclusive" or event.get("actual") != {"error": "unavailable"}:
                return False
        elif outcome == "passed":
            if not _same_row_values(event.get("actual"), observed_ui(expected, None)):
                return False
        elif outcome != "failed" or event.get("actual") not in (
            {"error": "mismatch"},
            {"error": "ambiguous"},
        ):
            return False
    passed = all(c["outcome"] == "passed" for c in checks)
    if not passed and not raised:
        conflict = result_conflict(
            [
                (c["expected"]["check"], c["expected"]["target"], c["actual"].get("error"))
                for c in checks
            ]
        )
        if conflict:
            if rejected is not None:
                for c in checks:
                    rejected[c["assertion_id"]] = conflict
            return False
    return bool(end.get("status") == ("ok" if passed else "fail"))


def _same_row_values(data: Any, reference: dict[str, Any]) -> bool:
    # JSON 1 == True == 1.0 in Python. Require exact types for counts and flags.
    return (
        isinstance(data, dict)
        and data == reference
        and all(type(data[k]) is type(v) for k, v in reference.items())
    )


def strict_action_metadata(start: dict[str, Any], end: dict[str, Any]) -> bool:
    """Check declared actionability and leaf count on a paired UI step.

    Writers always declare flags on the opening edge. A closing declaration
    is optional, but cannot contradict it. Callers also check the actual
    step boundaries, since the reported child count alone is insufficient.
    """
    return (
        start.get("weakenings") == []
        and ("weakenings" not in end or end["weakenings"] == [])
        and type(end.get("children")) is int
        and end["children"] == 0
    )


def _result_error(
    method: str, expected: dict[str, Any], actual: Any, passed: bool, *, planned: bool
) -> str | None:
    """Validate the observation itself independently of dispatch and pytest status."""
    if not passed:
        if (
            not isinstance(actual, dict)
            or len(actual) != 1
            or not isinstance(actual.get("error"), str)
        ):
            return "missing UI error observation"
    elif (
        not isinstance(actual, dict)
        or actual.get("target") != expected["target"]
        or "error" in actual
    ):
        return "missing or conflicting UI observation"
    elif ("visible" in actual and actual["visible"] is not True) or (
        "matched" in actual and actual["matched"] is not True
    ):
        return "conflicting UI observation"

    # Legacy standalone writers could declare only the target. Neither a
    # legacy declaration nor an omitted plan can stand in for the actual result.
    if method == "expect_text":
        if (planned or len(expected) != 1) and (
            not isinstance(expected.get("text"), str) or type(expected.get("exact")) is not bool
        ):
            return "invalid text expectation"
        unique = "unique" in expected
        if unique and expected["unique"] is not True:
            return "invalid unique text expectation"
        if passed and (
            "matched" not in actual
            or unique != ("unique" in actual)
            or (unique and actual["unique"] is not True)
            # Adding a success flag to an API payload cannot create UI proof.
            or len(actual) != (3 if unique else 2)
        ):
            return "missing matching text observation"
    elif method == "expect_visible":
        if (
            (planned or len(expected) != 1)
            and (len(expected) != 2 or expected.get("visible") is not True)
        ) or (passed and ("visible" not in actual or len(actual) != 2)):
            return "missing visible observation"
    elif method in ("expect_enabled", "expect_disabled"):
        enabled = method == "expect_enabled"
        if (
            len(expected) != 2
            or expected.get("enabled") is not enabled
            or (passed and (actual.get("enabled") is not enabled or len(actual) != 2))
        ):
            return "missing matching enabled state"
    elif method == "expect_value":
        if (
            expected.get("exact") is not True
            or expected.get("visible") is not True
            or not isinstance(expected.get("value_from_plan"), bool)
            or (passed and ("matched" not in actual or "visible" not in actual or len(actual) != 3))
        ):
            return "missing matching visible value"
    return None


def strict_step_edge(event: dict[str, Any]) -> bool:
    """Only omission (legacy writers) or an empty JSON array permits strict credit."""
    flags = event.get("weakenings", _MISSING)
    return flags is _MISSING or (isinstance(flags, list) and not flags)


def _record_weakenings(event: dict[str, Any], names: set[str] | None) -> str | None:
    """Keep the original labels only for a well-formed list. Never echo malformed data."""
    flags = event["weakenings"]
    if not isinstance(flags, list) or not all(isinstance(s, str) and s.strip() for s in flags):
        return "invalid step weakenings"
    if names is not None:
        names.update(flags)
    return None


@dataclasses.dataclass(slots=True)
class StepTimeline:
    """Attempt-local offsets for action review, in the original event sequence."""

    pairs: list[tuple[int, int]] = dataclasses.field(default_factory=list)
    # Event offset and one-based request number.
    writes: list[tuple[int, int]] = dataclasses.field(default_factory=list)
    nested: set[int] = dataclasses.field(default_factory=set)
    diagnostic_steps: dict[str, dict[str, Any]] | None = None


def ui_steps(
    events: list[dict[str, Any]],
    *,
    interrupted: dict[str, dict[str, Any]] | None = None,
    action_writes: dict[int, str] | None = None,
    rejected: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Only UI checks uninterrupted by test client writes can supply proof.

    The reviewer can keep the other boundaries for independent diagnostics.
    """
    return _ui_steps(
        events,
        interrupted=interrupted,
        rejected=rejected,
        single_attempt=False,
        action_writes=action_writes,
    )


def _ui_steps(
    events: list[dict[str, Any]],
    *,
    interrupted: dict[str, dict[str, Any]] | None,
    rejected: dict[str, str] | None,
    single_attempt: bool,
    timeline: StepTimeline | None = None,
    action_writes: dict[int, str] | None = None,
) -> dict[str, dict[str, Any]]:
    steps: dict[str, dict[str, Any]] = {}
    grouped: dict[str, dict[str, Any]] = {}
    tables: dict[str, dict[str, Any]] = {}
    stack: list[tuple[dict[str, Any], list[dict[str, Any]], int, int, int]] = []
    open_ids: set[str] = set()
    boundary_error = ""
    started = 0
    writes = 0
    requests = 0
    planned = False
    for offset, event in enumerate(events):
        kind = event.get("kind")
        if kind == "api.request":
            requests += 1
            if event.get("method") not in UI_READ_METHODS:
                writes += 1
                if timeline is not None:
                    timeline.writes.append((offset, requests))
                if action_writes is not None:
                    # Keep writes within any typed action even without a plan window.
                    for opened, _, _, _, _ in reversed(stack):
                        operation = opened.get("operation")
                        method = operation.get("method") if isinstance(operation, dict) else None
                        if method in ("click", "click_with", "fill", "upload", "select"):
                            action_writes[offset] = method
                            break
            continue
        if kind == "test.end":
            break
        if kind == "test.start":
            planned = isinstance(event.get("plan"), dict) and "schema" in event["plan"]
            inventory = event.get("assertions") or ()
            if not isinstance(inventory, (list, tuple)):
                return {}
            grouped = {
                a["id"]: a
                for a in inventory
                if isinstance(a, dict) and isinstance(a.get("id"), str) and "simultaneous" in a
            }
            tables = {
                a["id"]: a
                for a in inventory
                if isinstance(a, dict) and isinstance(a.get("id"), str) and "table" in a
            }
            # A second declaration can hide a conflicting owner or scope when
            # indexing by ID. Include ungrouped aliases of a grouped ID too.
            if (grouped or tables) and sum(
                1
                for a in inventory
                if isinstance(a, dict)
                and isinstance(a.get("id"), str)
                and (a["id"] in grouped or a["id"] in tables)
            ) != len(grouped) + len(tables):
                return {}
        elif kind == "step.start":
            step = event.get("step")
            if not isinstance(step, str) or not step or step in open_ids:
                boundary_error = boundary_error or "invalid or overlapping UI step ID"
            else:
                open_ids.add(step)
            started += 1
            stack.append((event, [], writes, started, offset))
        elif kind == "assertion" and stack:
            stack[-1][1].append(event)
        elif kind == "step.end":
            if not stack:
                boundary_error = boundary_error or "unexpected UI step end"
                continue
            start, observations, initial, ordinal, first = stack.pop()
            opening = start.get("step")
            if isinstance(opening, str):
                open_ids.discard(opening)
            if opening != event.get("step"):
                boundary_error = boundary_error or "mismatched UI step end"
            elif timeline is not None and not boundary_error:
                timeline.pairs.append((first, offset))
                if started != ordinal:
                    timeline.nested.add(first)
            # Wrappers and actions still count as nested steps and contribute
            # writes to their parents, but cannot supply an assertion here.
            if not observations:
                continue
            # Include writes after the observation and inside nested steps.
            destination = steps if writes == initial else interrupted
            if destination is None:
                continue
            op = event.get("operation")
            if not isinstance(op, dict):
                continue
            # Only a fully validated, strict attempt can reuse the index.
            # A malformed member invalidates its siblings in the same check.
            if not single_attempt:
                if any(assertion_errors(e) for e in observations):
                    continue
                if destination is steps and not (
                    strict_step_edge(start) and strict_step_edge(event)
                ):
                    if rejected is not None:
                        for observation in observations:
                            rejected[observation["assertion_id"]] = "non-strict UI check"
                    continue
            if destination is steps and "weakenings" not in start:
                if rejected is not None:
                    for observation in observations:
                        rejected[observation["assertion_id"]] = "missing UI actionability flags"
                continue
            if op.get("method") == "expect_together":
                # The declared child count alone cannot exclude a nested
                # operation between two supposedly simultaneous checks.
                if (
                    started != ordinal
                    or type(event.get("children")) is not int
                    or event["children"] != 0
                ):
                    if rejected is not None:
                        group_error = (
                            "nested step inside simultaneous UI check"
                            if started != ordinal
                            else "invalid child count for simultaneous UI check"
                        )
                        for observation in observations:
                            rejected[observation["assertion_id"]] = group_error
                    continue
                if _row_proof(
                    start,
                    event,
                    observations,
                    grouped,
                    single_attempt=single_attempt,
                    rejected=rejected,
                ):
                    for observation in observations:
                        destination[observation["assertion_id"]] = start
                continue
            if len(observations) != 1:
                continue
            check = observations[0]
            aid = str(check.get("assertion_id"))
            if aid in grouped:
                continue
            if not isinstance(op.get("method"), str):
                continue
            method = op["method"]
            if (
                method not in UI_CHECKS
                or not isinstance(start.get("step"), str)
                or not start["step"]
                or check.get("oracle_kind") != "ui"
                or start["step"] != check.get("step")
                or start["step"] != event.get("step")
                or op.get("producer") != f"testence.dsl.steps.Actions.{method}"
                or not isinstance(op.get("engine_type"), str)
                or not op["engine_type"]
                or start.get("operation") != {**op, "dispatch": "not_called"}
            ):
                continue
            if not single_attempt:
                scope = attempt_scope(start)
                if (
                    _scope_error(start)
                    or attempt_scope(check) != scope
                    or attempt_scope(event) != scope
                ):
                    continue
            outcome = check.get("outcome")
            if outcome not in ("passed", "failed", "inconclusive"):
                continue
            if event.get("status") != ("ok" if outcome == "passed" else "fail"):
                continue
            # A visual mismatch is returned by compare_baseline before the DSL raises.
            dispatch = (
                "returned"
                if outcome == "passed" or (method == "expect_screenshot" and outcome == "failed")
                else "raised"
            )
            if op.get("dispatch") != dispatch:
                continue
            # A declared zero alone cannot override the observed sequence.
            children = event.get("children")
            if started != ordinal or type(children) is not int or children != 0:
                if rejected is not None:
                    rejected[aid] = (
                        "nested step inside UI check"
                        if started != ordinal
                        else "invalid child count for UI check"
                    )
                if destination is interrupted:
                    destination[aid] = start
                continue
            expected = check.get("expected")
            if method == "expect_table" or tables:
                declared = tables.get(aid)
                if method == "expect_table":
                    if (
                        not declared
                        or declared.get("claim_id") != check.get("claim_id")
                        or declared.get("oracle") != "ui"
                        or declared.get("required", True) is not True
                        or not isinstance(expected, dict)
                        or set(expected) != {"target", "table_digest", "row_count"}
                        or type(expected["row_count"]) is not int
                        or expected["row_count"] <= 0
                        or not isinstance(expected["table_digest"], str)
                        or not re.fullmatch("sha256:[a-f0-9]{64}", expected["table_digest"])
                        or not _same_row_values(declared["table"], expected)
                        or (
                            outcome == "passed"
                            and not _same_row_values(check.get("actual"), expected)
                        )
                    ):
                        continue
                elif declared:
                    continue
            if method == "expect_screenshot":
                from .visual import observation_error

                reason = observation_error(expected, check.get("actual"), outcome)
            else:
                if (
                    not isinstance(start.get("target"), str)
                    or not start["target"]
                    or not isinstance(expected, dict)
                    or expected.get("target") != start["target"]
                ):
                    continue
                reason = _result_error(
                    method, expected, check.get("actual"), outcome == "passed", planned=planned
                )
            if reason:
                if rejected is not None:
                    rejected[aid] = reason
                if destination is interrupted:
                    destination[aid] = start
                continue
            destination[aid] = start
    # A closed leaf is not sufficient when the enclosing steps are corrupt.
    # Keep the independent observations and any more specific rejections.
    if stack or boundary_error:
        # A missing action end invalidates the attempt. Preserve the closed
        # checks for an additional ordering diagnostic only if pairing up
        # to this point was unambiguous. Never return them as proof.
        if timeline is not None and not boundary_error:
            timeline.diagnostic_steps = steps
        if rejected is not None:
            for aid in steps:
                rejected.setdefault(aid, boundary_error or "unclosed UI step")
        return {}
    return steps


def assertion_errors(event: dict[str, Any]) -> list[str]:
    """Return field names only, in deterministic order, for any JSON payload."""
    errors = []
    # Explicit JSON null is a possible oracle value. Absence is not.
    if "actual" not in event:
        errors.append("actual")
    for field in ("assertion_id", "claim_id"):
        value = event.get(field)
        if not isinstance(value, str) or not value or value.isspace():
            errors.append(field)
    if "expected" not in event:
        errors.append("expected")
    oracle = event.get("oracle_kind")
    if not isinstance(oracle, str) or oracle not in ASSERTION_ORACLES:
        errors.append("oracle_kind")
    outcome = event.get("outcome")
    if not isinstance(outcome, str) or outcome not in ASSERTION_OUTCOMES:
        errors.append("outcome")
    source = event.get("source")
    if not isinstance(source, str) or not source or source.isspace():
        errors.append("source")
    return errors


def assertion_inventory(
    start: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Keep the required denominator even if a duplicate optional ID comes last."""
    items = start.get("assertions", ())
    if not isinstance(items, (list, tuple)):
        return {}, "invalid assertion inventory"
    declared: dict[str, dict[str, Any]] = {}
    error = None
    for item in items:
        key = item.get("id") if isinstance(item, dict) else None
        if not isinstance(key, str) or not key:
            error = "duplicate or missing assertion declaration ID"
            continue
        if not isinstance(item.get("required", True), bool):
            error = "invalid required flag in assertion declaration"
        if key in declared:
            error = "duplicate or missing assertion declaration ID"
            if item.get("required") is False:
                continue
        declared[key] = item
    return declared, error


class AttemptEvidence(NamedTuple):
    observed: dict[str, list[dict[str, Any]]]
    invalid: set[str]
    error: str | None


def index_attempt(
    events: list[dict[str, Any]],
    start: dict[str, Any],
    *,
    ui: bool,
    terminal: dict[str, Any] | None = None,
    weakenings: set[str] | None = None,
) -> AttemptEvidence:
    """Bind the entire check to its attempt, including independent observations."""
    # Older standalone non-UI streams carry digests only on test.start.
    plan = start.get("plan")
    strict = (
        ui
        or (isinstance(plan, dict) and "schema" in plan)
        or any(
            e.get("kind") in ("assertion", "step.start", "step.end", "test.end")
            and any(k in e for k in _DIGEST_FIELDS)
            for e in events
        )
    )
    identity = attempt_scope(start)
    if not strict:
        identity = attempt_scope({k: v for k, v in start.items() if k not in _DIGEST_FIELDS})
    active = ended = False
    request_error = None
    observed: dict[str, list[dict[str, Any]]] = {}
    invalid: set[str] = set()
    error = None
    for event in events:
        kind = event.get("kind")
        if kind == "test.start":
            if active or ended or event is not start:
                error = "duplicate attempt start"
            active = True
            continue
        if ui and kind == "api.request":
            if active and attempt_scope(event) != identity:
                request_error = "test API request belongs to a different attempt"
            continue
        if kind not in ("step.start", "step.end", "assertion", "test.end"):
            continue
        issue = None
        if not active:
            issue = "evidence outside attempt boundaries"
        elif (
            kind == "test.end"
            and event.get("synthetic") is True
            and event.get("status") == "aborted"
        ):
            # Reconciliation can only describe the interruption. It has no
            # recorded end with which to compare the attempt's identity.
            issue = "missing attempt end"
        elif attempt_scope(event) != identity:
            issue = "evidence belongs to a different attempt"
        if kind == "test.end":
            active, ended = False, True
            if (
                terminal is not None
                and terminal is not event
                and (terminal != event or attempt_scope(terminal) != identity)
            ):
                issue = "different terminal event"
        elif kind == "assertion":
            aid = event.get("assertion_id")
            if not isinstance(aid, str) or not aid or aid in observed:
                issue = "duplicate or missing assertion ID"
            elif errors := assertion_errors(event):
                issue = (
                    "invalid assertion outcome"
                    if errors == ["outcome"]
                    else "invalid assertion event field(s): " + ", ".join(errors)
                )
            key = aid if isinstance(aid, str) else ""
            observed.setdefault(key, []).append(event)
            if issue:
                invalid.add(key)
        elif not strict_step_edge(event):
            # Only step.start and step.end remain. Collect here so every attempt
            # checks both edges without another traversal of the event stream.
            problem = _record_weakenings(event, weakenings)
            issue = issue or problem
        error = error or issue
    if scope_error := _scope_error(start):
        error = error or scope_error
        invalid.update(observed)
    return AttemptEvidence(
        observed, invalid, (error or request_error) if ended else "missing attempt end"
    )


def index_ui_attempt(
    events: list[dict[str, Any]],
    start: dict[str, Any],
    *,
    interrupted: dict[str, dict[str, Any]],
    rejected: dict[str, str],
    terminal: dict[str, Any] | None = None,
    weakenings: set[str] | None = None,
    timeline: StepTimeline | None = None,
    action_writes: dict[int, str] | None = None,
) -> tuple[AttemptEvidence, dict[str, dict[str, Any]]]:
    """Reuse strict membership only for the same, fully indexed event stream."""
    if weakenings is None:
        weakenings = set()
    evidence = index_attempt(events, start, ui=True, terminal=terminal, weakenings=weakenings)
    steps = _ui_steps(
        events,
        interrupted=interrupted,
        rejected=rejected,
        single_attempt=evidence.error is None and not weakenings,
        timeline=timeline,
        action_writes=action_writes,
    )
    return evidence, steps


def _matches_binding(checks: list[dict[str, Any]], declaration: dict[str, Any]) -> bool:
    claim = declaration.get("claim_id")
    oracle = declaration.get("oracle")
    for check in checks:
        if check.get("claim_id") != claim or check.get("oracle_kind") != oracle:
            return False
    return True


def evaluate_attempt(events: list[dict[str, Any]], terminal: dict[str, Any]) -> dict[str, Any]:
    """Return an assurance projection without changing the execution status."""

    execution_status = str(terminal.get("status") or "unknown")
    if events and events[0].get("kind") == "test.start":
        start = events[0]
    else:
        start = next((event for event in events if event.get("kind") == "test.start"), {})
    declared, inventory_error = assertion_inventory(start)
    inventory: set[str] = set()
    ui: set[str] = set()
    persistence = {}
    for key, spec in declared.items():
        if spec.get("oracle") == "ui":
            ui.add(key)
        if spec.get("required") is not False:
            inventory.add(key)
            if "persistence" in spec:
                persistence[key] = spec["persistence"]
    interrupted: dict[str, dict[str, Any]] = {}
    rejected: dict[str, str] = {}
    steps: dict[str, dict[str, Any]] = {}
    action_writes: dict[int, str] = {}
    flags: set[str] = set()
    if ui:
        evidence, steps = index_ui_attempt(
            events,
            start,
            interrupted=interrupted,
            rejected=rejected,
            terminal=terminal,
            weakenings=flags,
            action_writes=action_writes,
        )
        observed, invalid, integrity = evidence
    elif declared:
        observed, invalid, integrity = index_attempt(
            events, start, ui=False, terminal=terminal, weakenings=flags
        )
    else:
        # Unbound recordings have no assurance contract. Preserve their diagnostics.
        observed, invalid, integrity = {}, set(), None
        for event in events:
            if event.get("kind") == "assertion":
                aid = event.get("assertion_id")
                observed.setdefault(aid if isinstance(aid, str) else "", []).append(event)
            elif event.get("kind") in ("step.start", "step.end") and not strict_step_edge(event):
                problem = _record_weakenings(event, flags)
                integrity = integrity or problem
    read_errors: dict[str, str] = {}
    if persistence:
        from .persistence import persistence_errors

        read_errors = persistence_errors(events, persistence, steps)

    missing = inventory.difference(observed)
    duplicates = []
    unknown = set()
    binding_errors = []
    unsupported = []
    failed = inconclusive = False
    observed_required = 0
    for key, checks in observed.items():
        if len(checks) != 1:
            duplicates.append(key)
        declaration = declared.get(key)
        if declaration is None:
            unknown.add(key or "<missing>")
            continue
        missing_ui = key in ui and key not in steps
        if missing_ui:
            unsupported.append(key)
        # A mismatch on any occurrence invalidates the entire binding. Still
        # report both a duplicate and a missing UI step when applicable.
        if not _matches_binding(checks, declaration):
            binding_errors.append(key)
            continue
        # index_attempt reports duplicate IDs as integrity errors.
        if len(checks) != 1:
            continue
        outcome = checks[0].get("outcome")
        if outcome == "failed":
            failed = True
        elif outcome == "inconclusive":
            inconclusive = True
        elif (
            outcome == "passed"
            and key in inventory
            and key not in invalid
            and not missing_ui
            and key not in read_errors
        ):
            observed_required += 1

    raw_plan = start.get("plan")
    plan: dict[str, Any] = raw_plan if isinstance(raw_plan, dict) else {}
    digest_errors: list[str] = []
    plan_digest = str(start.get("plan_digest") or "")
    test_digest = str(start.get("test_digest") or "")
    if not plan_digest.startswith("sha256:") or plan.get("digest") != plan_digest:
        digest_errors.append("plan_digest")
    if len(test_digest) != 71 or not test_digest.startswith("sha256:"):
        digest_errors.append("test_digest")
    if start.get("policy_digest") != POLICY_DIGEST and (
        ui or start.get("policy_digest") != _PREVIOUS_DIGEST
    ):
        digest_errors.append("policy_digest")

    reasons: list[str] = []
    weakenings = sorted(flags)
    if weakenings:
        reasons.append("actionability weakened: " + ", ".join(weakenings))
    if not inventory:
        reasons.append("no required assertion inventory is bound")
    if missing:
        reasons.append("missing required assertions: " + ", ".join(sorted(missing)))
    if duplicates:
        reasons.append("duplicate assertions: " + ", ".join(sorted(duplicates)))
    if unknown:
        reasons.append("unknown assertions: " + ", ".join(sorted(unknown)))
    if binding_errors:
        reasons.append("assertion binding mismatch: " + ", ".join(sorted(binding_errors)))
    if action_writes:
        reasons.append(
            "unexpected test API request during UI action: "
            + ", ".join(sorted(set(action_writes.values())))
        )
    if interrupted:
        reasons.append(
            "unexpected test API request during UI check: " + ", ".join(sorted(interrupted))
        )
    if unsupported:
        unsupported.sort()
        missing_steps = [
            aid for aid in unsupported if aid not in interrupted and aid not in rejected
        ]
        if missing_steps:
            reasons.append("missing bound UI check step: " + ", ".join(missing_steps))
        for aid in unsupported:
            if aid in rejected:
                reasons.append(f"{aid}: {rejected[aid]}")
    for aid, reason in sorted(read_errors.items()):
        reasons.append(f"unverified persistence {aid}: {reason}")
    if digest_errors:
        reasons.append("missing or stale proof digests: " + ", ".join(digest_errors))

    if inventory_error:
        reasons.append(inventory_error)
    if integrity:
        reasons.append(integrity)
    if execution_status in {"aborted", "not_run", "skipped"}:
        assurance = "inconclusive"
        reasons.append(f"execution ended as {execution_status}")
    elif inventory_error or integrity or unsupported or read_errors or action_writes:
        assurance = "unverified"
    elif failed:
        if duplicates or unknown or binding_errors or digest_errors:
            assurance = "unverified"
        else:
            assurance = "violated"
            reasons = ["one or more assertions failed"]
    elif inconclusive:
        assurance = "inconclusive"
        reasons = ["one or more assertions were inconclusive"]
    elif execution_status != "passed":
        assurance = "inconclusive"
        reasons = ["execution failed without a decisive assertion"]
    elif duplicates or unknown or binding_errors or digest_errors or weakenings:
        assurance = "unverified"
    else:
        assurance = "unverified" if reasons else "verified"

    return {
        "assurance": assurance,
        "assurance_reasons": reasons,
        "required_assertions": len(inventory),
        "observed_required_assertions": observed_required,
        "weakenings": weakenings,
    }
