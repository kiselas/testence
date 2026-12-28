"""Proof assurance is evaluated independently from pytest execution outcome."""

from __future__ import annotations

import hashlib
import json
import re
from operator import itemgetter
from typing import Any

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

READ_ONLY_API_METHODS = ("GET", "HEAD", "OPTIONS")
UI_CHECKS = frozenset(
    {
        "expect_text",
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
    "attempt",
    "project_id",
    "run_id",
    "attempt_id",
    "variant_id",
    "plan_digest",
    "test_digest",
    "policy_digest",
)
_UI_IDENTITY = ("step", *_ATTEMPT_IDENTITY)
# The optional attempt number is normally absent even in current ledgers.
_IDENTITY_KEYS = tuple(k for k in _ATTEMPT_IDENTITY if k != "attempt")
_identity_fields = itemgetter(*_IDENTITY_KEYS)


def _attempt_identity(event: dict[str, Any]) -> tuple[Any, ...]:
    try:
        return _identity_fields(event), event.get("attempt")
    except KeyError:
        return tuple(event.get(k) for k in _IDENTITY_KEYS), event.get("attempt")


def clock_steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return matched clock starts for one attempt, or reject incomplete dispatch.

    An empty result only means no recorded DSL clock calls. Native time changes,
    old writers and the expected context/order are outside this check.
    """
    completed: list[dict[str, Any]] = []
    pending = None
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
            if completed and any(
                completed[0].get(k) != event.get(k) for k in _UI_IDENTITY if k != "step"
            ):
                raise ValueError("Mixed clock attempts")
            pending = event
            seen.add(step)
            continue
        if (
            pending is None
            or any(pending.get(k) != event.get(k) for k in _UI_IDENTITY)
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
) -> bool:
    from .together import document_root, expected_ui, observed_ui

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
        or not start.get("step")
        or any(start.get(k) != e.get(k) for e in (*checks, end) for k in _UI_IDENTITY)
    ):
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
        if not _same_ui_values(event.get("expected"), expected):
            return False
        outcome = event.get("outcome")
        if raised:
            if outcome != "inconclusive" or event.get("actual") != {"error": "unavailable"}:
                return False
        elif outcome == "passed":
            if not _same_ui_values(event.get("actual"), observed_ui(expected, None)):
                return False
        elif outcome != "failed" or event.get("actual") not in (
            {"error": "mismatch"},
            {"error": "ambiguous"},
        ):
            return False
    passed = all(c["outcome"] == "passed" for c in checks)
    return bool(end.get("status") == ("ok" if passed else "fail"))


def _same_ui_values(data: Any, reference: dict[str, Any]) -> bool:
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


def ui_steps(
    events: list[dict[str, Any]],
    *,
    interrupted: dict[str, dict[str, Any]] | None = None,
    action_writes: dict[int, str] | None = None,
    rejected: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Bind UI observations, excluding checks interrupted by test client writes.

    A caller reviewing action windows can retain the interrupted boundaries
    separately. They are never proof, even for an otherwise valid snapshot.
    """
    steps: dict[str, dict[str, Any]] = {}
    grouped: dict[str, dict[str, Any]] = {}
    stack: list[tuple[dict[str, Any], list[dict[str, Any]], int]] = []
    writes = 0
    leaf_start: dict[str, Any] | None = None
    for position, event in enumerate(events):
        kind = event.get("kind")
        if kind == "api.request" and event.get("method") not in READ_ONLY_API_METHODS:
            writes += 1
            if action_writes is not None:
                # A recorded test-client mutation inside a gesture is
                # independent of any wider window specified by the plan.
                for opened, _, _ in reversed(stack):
                    op = opened.get("operation")
                    method = op.get("method") if isinstance(op, dict) else None
                    if method in ("click", "click_with", "fill", "upload"):
                        action_writes[position] = method
                        break
            continue
        if kind == "test.end":
            break
        if kind == "test.start":
            inventory = event.get("assertions") or ()
            grouped = {
                a["id"]: a
                for a in inventory
                if isinstance(a, dict) and isinstance(a.get("id"), str) and "simultaneous" in a
            }
            # A second declaration can hide a conflicting owner or scope when
            # indexing by ID. Include ungrouped aliases of a grouped ID too.
            if grouped and sum(
                1
                for a in inventory
                if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"] in grouped
            ) != len(grouped):
                return {}
        elif kind == "step.start":
            stack.append((event, [], writes))
            leaf_start = event
        elif kind == "assertion" and stack:
            stack[-1][1].append(event)
        elif kind == "step.end" and stack:
            start, observations, initial = stack.pop()
            # A nested action can create the very result being checked. Only
            # adjacent step edges form a leaf, regardless of the declared count.
            leaf = start is leaf_start
            leaf_start = None
            if not observations:
                continue
            destination = steps if writes == initial else interrupted
            if destination is None:
                continue
            # Keep the more specific API diagnostic for interrupted checks.
            if destination is steps and (not leaf or not strict_action_metadata(start, event)):
                if rejected is not None:
                    reason = (
                        "nested step inside UI check"
                        if not leaf
                        else "UI check requires empty weakenings and zero children"
                    )
                    for observation in observations:
                        aid = observation.get("assertion_id")
                        if observation.get("oracle_kind") == "ui" and isinstance(aid, str):
                            rejected[aid] = reason
                continue
            operation = event.get("operation")
            if isinstance(operation, dict) and operation.get("method") == "expect_together":
                if _row_proof(start, event, observations, grouped):
                    for observation in observations:
                        destination[observation["assertion_id"]] = start
                continue
            if len(observations) != 1:
                continue
            check = observations[0]
            if str(check.get("assertion_id")) in grouped:
                continue
            op = event.get("operation")
            if not isinstance(op, dict) or not isinstance(op.get("method"), str):
                continue
            method = op["method"]
            if (
                method not in UI_CHECKS
                or not start.get("step")
                or check.get("oracle_kind") != "ui"
                or any(start.get(k) != e.get(k) for e in (check, event) for k in _UI_IDENTITY)
                or op.get("producer") != f"testence.dsl.steps.Actions.{method}"
                or not isinstance(op.get("engine_type"), str)
                or not op["engine_type"]
                or start.get("operation") != {**op, "dispatch": "not_called"}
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
            expected = check.get("expected")
            if method != "expect_screenshot" and (
                not start.get("target")
                or not isinstance(expected, dict)
                or expected.get("target") != start["target"]
            ):
                continue
            if method == "expect_text" and isinstance(expected, dict):
                # A successful dispatch alone cannot turn an API payload into
                # a browser observation. Check ordinary and unique text alike.
                unique = "unique" in expected
                if unique and expected["unique"] is not True:
                    continue
                match = {"target": start["target"], "matched": True}
                if unique:
                    match["unique"] = True
                if outcome == "passed" and not _same_ui_values(check.get("actual"), match):
                    continue
            if method in ("expect_visible", "expect_enabled", "expect_disabled"):
                state = {"target": start["target"]}
                if method == "expect_visible":
                    state["visible"] = True
                else:
                    state["enabled"] = method == "expect_enabled"
                if not _same_ui_values(expected, state) or (
                    outcome == "passed" and not _same_ui_values(check.get("actual"), state)
                ):
                    continue
            if method == "expect_value":
                value_match = {"target": start["target"], "matched": True, "visible": True}
                if (
                    not isinstance(expected, dict)
                    or expected.get("exact") is not True
                    or expected.get("visible") is not True
                    or not isinstance(expected.get("value_from_plan"), bool)
                    or (
                        outcome == "passed"
                        and not _same_ui_values(check.get("actual"), value_match)
                    )
                ):
                    continue
            destination[str(check.get("assertion_id"))] = start
    return steps


def assertion_errors(event: dict[str, Any]) -> list[str]:
    required = (
        "assertion_id",
        "claim_id",
        "oracle_kind",
        "outcome",
        "expected",
        "actual",
        "source",
    )
    errors = [field for field in required if field not in event]
    if event.get("outcome") not in ASSERTION_OUTCOMES:
        errors.append("outcome")
    if event.get("oracle_kind") not in ASSERTION_ORACLES:
        errors.append("oracle_kind")
    for field in ("assertion_id", "claim_id", "source"):
        if field in event and (not isinstance(event[field], str) or not event[field]):
            errors.append(field)
    return sorted(set(errors))


def _inventory_error(start: dict[str, Any]) -> str | None:
    """Reject ambiguous declarations before an optional alias can hide a required ID."""
    keys: set[str] = set()
    for item in start.get("assertions") or ():
        key = item.get("id") if isinstance(item, dict) else None
        if not isinstance(key, str) or not key or key in keys:
            return "duplicate or missing assertion declaration ID"
        if not isinstance(item.get("required", True), bool):
            return "invalid required flag in assertion declaration"
        keys.add(key)
    return None


def attempt_evidence_error(events: list[dict[str, Any]], start: dict[str, Any]) -> str | None:
    """Check attempt boundaries before indexing observations by assertion ID."""
    if error := _inventory_error(start):
        return error
    identity = _attempt_identity(start)
    active = ended = False
    seen: set[str] = set()
    for event in events:
        kind = event.get("kind")
        if kind == "test.start":
            if active or ended or event is not start:
                return "duplicate attempt start"
            active = True
            continue
        if kind == "api.request":
            if active and _attempt_identity(event) != identity:
                return "test API request belongs to a different attempt"
            continue
        if kind not in ("step.start", "step.end", "assertion", "test.end"):
            continue
        if not active:
            return "evidence outside attempt boundaries"
        if _attempt_identity(event) != identity:
            return "evidence belongs to a different attempt"
        if kind == "test.end":
            active, ended = False, True
        elif kind == "assertion":
            aid = event.get("assertion_id")
            if not isinstance(aid, str) or not aid or aid in seen:
                return "duplicate or missing assertion ID"
            seen.add(aid)
    return None if ended else "missing attempt end"


def evaluate_attempt(events: list[dict[str, Any]], terminal: dict[str, Any]) -> dict[str, Any]:
    """Return an assurance projection without changing the execution status."""

    execution_status = str(terminal.get("status") or "unknown")
    start = next((event for event in events if event.get("kind") == "test.start"), {})
    declared: dict[str, dict[str, Any]] = {}
    for item in start.get("assertions") or ():
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            continue
        key = item["id"]
        # Duplicates invalidate assurance. Keep the required denominator
        # even when an optional declaration occurs last.
        if key not in declared or item.get("required") is not False:
            declared[key] = item
    inventory = {key: item for key, item in declared.items() if item.get("required") is not False}
    observed: dict[str, list[dict[str, Any]]] = {}
    unknown: list[str] = []
    for event in events:
        if event.get("kind") != "assertion":
            continue
        assertion_id = str(event.get("assertion_id") or "")
        if assertion_id not in declared:
            unknown.append(assertion_id or "<missing>")
        observed.setdefault(assertion_id, []).append(event)

    missing = sorted(set(inventory) - set(observed))
    duplicates = sorted(key for key, values in observed.items() if len(values) != 1)
    binding_errors = sorted(
        assertion_id
        for assertion_id, assertion_events in observed.items()
        if assertion_id in declared
        and any(
            event.get("claim_id") != declared[assertion_id].get("claim_id")
            or event.get("oracle_kind") != declared[assertion_id].get("oracle")
            for event in assertion_events
        )
    )
    ui = {key for key, spec in declared.items() if spec.get("oracle") == "ui"}
    interrupted: dict[str, dict[str, Any]] = {}
    action_writes: dict[int, str] = {}
    rejected: dict[str, str] = {}
    steps = (
        ui_steps(events, interrupted=interrupted, action_writes=action_writes, rejected=rejected)
        if ui
        else {}
    )
    unsupported = sorted((ui & observed.keys()) - steps.keys())
    persistence = {
        key: spec["persistence"] for key, spec in inventory.items() if "persistence" in spec
    }
    read_errors: dict[str, str] = {}
    if persistence:
        from .persistence import persistence_errors

        read_errors = persistence_errors(events, persistence, steps)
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
    labels: set[str] = set()
    invalid_flags = False
    for event in events:
        if "weakenings" not in event or event.get("kind") not in ("step.start", "step.end"):
            continue
        flags = event["weakenings"]
        if not isinstance(flags, list):
            invalid_flags = True
        elif flags:
            if all(isinstance(flag, str) and flag.strip() for flag in flags):
                labels.update(flags)
            else:
                invalid_flags = True
    if invalid_flags:
        reasons.append("invalid step weakenings")
    weakenings = sorted(labels)
    if weakenings:
        reasons.append("actionability weakened: " + ", ".join(weakenings))
    if not inventory:
        reasons.append("no required assertion inventory is bound")
    if missing:
        reasons.append("missing required assertions: " + ", ".join(missing))
    if duplicates:
        reasons.append("duplicate assertions: " + ", ".join(duplicates))
    if unknown:
        reasons.append("unknown assertions: " + ", ".join(sorted(set(unknown))))
    if binding_errors:
        reasons.append("assertion binding mismatch: " + ", ".join(binding_errors))
    if action_writes:
        reasons.append(
            "unexpected test API request during UI action: "
            + ", ".join(sorted(set(action_writes.values())))
        )
    if interrupted:
        reasons.append(
            "unexpected test API request during UI check: " + ", ".join(sorted(interrupted))
        )
    missing_steps = []
    for aid in unsupported:
        if aid in interrupted:
            continue
        if aid in rejected:
            reasons.append(f"{rejected[aid]}: {aid}")
        else:
            missing_steps.append(aid)
    if missing_steps:
        reasons.append("missing bound UI check step: " + ", ".join(missing_steps))
    for aid, reason in sorted(read_errors.items()):
        reasons.append(f"unverified persistence {aid}: {reason}")
    if digest_errors:
        reasons.append("missing or stale proof digests: " + ", ".join(digest_errors))

    valid_events = [
        event
        for assertion_id, assertion_events in observed.items()
        for event in assertion_events
        if assertion_id in declared and assertion_id not in binding_errors
    ]
    integrity = attempt_evidence_error(events, start) if ui else _inventory_error(start)
    if integrity:
        reasons.append(integrity)
    if execution_status in {"aborted", "not_run", "skipped"}:
        assurance = "inconclusive"
        reasons.append(f"execution ended as {execution_status}")
    elif integrity or unsupported or read_errors or action_writes or invalid_flags:
        assurance = "unverified"
    elif any(event.get("outcome") == "failed" for event in valid_events):
        if duplicates or unknown or binding_errors or digest_errors:
            assurance = "unverified"
        else:
            assurance = "violated"
            reasons = ["one or more assertions failed"]
    elif any(event.get("outcome") == "inconclusive" for event in valid_events):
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
        "observed_required_assertions": sum(
            1
            for assertion_id, assertion_events in observed.items()
            if assertion_id in inventory
            and assertion_id not in binding_errors
            and assertion_id not in unsupported
            and assertion_id not in read_errors
            and len(assertion_events) == 1
            and assertion_events[0].get("outcome") == "passed"
        ),
        "weakenings": weakenings,
    }
