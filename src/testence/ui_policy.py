"""Additional CI coverage checks against a separately reviewed UI plan."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from .assurance import (
    READ_ONLY_API_METHODS,
    UI_CHECKS,
    attempt_evidence_error,
    strict_action_metadata,
    ui_steps,
)
from .contracts._validation import known_fields, mapping, text
from .contracts.plan import PlanSpec
from .engine import BUILTIN_ENGINE_TYPES
from .evidence.reconcile import RequestOwners
from .export import LoadedRun, Test
from .persistence import persistence_errors, persistence_rules
from .together import validate_groups

_DOM_CHECKS = UI_CHECKS - {"expect_screenshot"}
_RULE_FIELDS = {
    "check",
    "target",
    "actions",
    "actions_after",
    "transition_from",
    "context_from",
    "unique",
    "together",
}
_ACTIONS = ("click", "fill", "upload")
_ACTION_FIELDS = {"method", "target", "context_from"}


def missing_ui_claims(plan: PlanSpec) -> set[str]:
    covered = {a.claim_id for a in plan.assertions if a.required and a.oracle == "ui"}
    return {c.id for c in plan.claims if c.required and "ui" in c.oracles} - covered


def _validate_transition(
    aid: str, previous: str, rules: Mapping[str, Any], expected: dict[str, Any]
) -> None:
    """A transition must be observable as two different, approved states."""
    before = rules.get(previous)
    after = rules[aid]
    label = f"{aid}.transition_from"
    if not isinstance(before, dict) or before.get("target") != after["target"]:
        raise ValueError(f"{label} requires a rule for the same target")
    pair = (before.get("check"), after["check"])
    if pair in (("expect_text", "expect_text"), ("expect_value", "expect_value")):
        first, last = expected[previous], expected[aid]
        if not (
            isinstance(first, str)
            and first.strip()
            and isinstance(last, str)
            and last.strip()
            and first.strip() != last.strip()
        ):
            noun = "text" if pair[0] == "expect_text" else "value"
            raise ValueError(f"{label} requires distinct, non-empty exact {noun} expectations")
    elif pair not in (("expect_enabled", "expect_disabled"), ("expect_disabled", "expect_enabled")):
        raise ValueError(f"{label} requires exact text, exact values or opposite enabled states")
    else:
        for key in (previous, aid):
            desired = rules[key]["check"].removeprefix("expect_")
            if expected[key] is not None and expected[key] != desired:
                raise ValueError(f"{label} conflicts with the expected state of {key}")


def _validate_contexts(
    plan: PlanSpec,
    rules: Mapping[str, Any],
    required: dict[str, str],
    predecessors: dict[str, str],
) -> None:
    """Include every referenced actor and collapse simultaneous checks into one node."""
    from graphlib import CycleError, TopologicalSorter

    def node(aid: str) -> tuple[str, str]:
        group = rules.get(aid, {}).get("together")
        return ("group", group) if group else ("check", aid)

    graph: TopologicalSorter[tuple[str, str]] = TopologicalSorter()
    for aid, previous in predecessors.items():
        graph.add(node(aid), node(previous))
    for aid, rule in rules.items():
        if "context_from" not in rule:
            continue
        owner = rule["context_from"]
        refs: set[str] = set()
        for item in (rule, *rule.get("actions", ())):
            if "context_from" not in item:
                continue
            ref = text(item, "context_from", aid)
            if ref == item["context_from"] and ref in refs:
                continue
            if (
                ref != item["context_from"]
                or ref not in rules
                or any(
                    required[aid] in case.claims and required[ref] not in case.claims
                    for case in plan.scenarios
                )
            ):
                raise ValueError(f"{aid}.context_from requires a UI rule in the same scenario")
            if ref != owner and ("together" in rule or "transition_from" in rule):
                raise ValueError(
                    f"{aid}.context_from must match for grouped checks and transitions"
                )
            refs.add(ref)
        graph.add(node(aid), *(node(ref) for ref in refs))
    try:
        graph.prepare()
    except CycleError as exc:
        raise ValueError("cycle in context_from or UI action boundaries") from exc


def ui_rules(plan: PlanSpec) -> dict[str, Any]:
    """Optional exact action and result constraints, keyed by required UI assertion."""
    rules = mapping((plan.extensions or {}).get("x-testence-ui", {}), "x-testence-ui")
    required = {a.id: a.claim_id for a in plan.assertions if a.required and a.oracle == "ui"}
    known_fields(rules, set(required), "x-testence-ui")
    predecessors: dict[str, str] = {}
    scoped = False
    for aid, raw in rules.items():
        spec = mapping(raw, aid)
        known_fields(spec, _RULE_FIELDS, aid)
        check = text(spec, "check", aid)
        if check not in _DOM_CHECKS and not (check == "expect_count" and "together" in spec):
            raise ValueError(f"{aid}: expected a DOM check")
        if "unique" in spec and (spec["check"] != "expect_text" or spec["unique"] is not True):
            raise ValueError(f"{aid}.unique requires expect_text and literal true")
        text(spec, "target", aid)
        if "context_from" in spec:
            scoped = True
        actions = spec.get("actions", [])
        if not isinstance(actions, list):
            raise ValueError(f"{aid}.actions must be an array")
        if "actions_after" in spec and "transition_from" in spec:
            raise ValueError(f"{aid}: transition_from already sets the actions_after boundary")
        field = "transition_from" if "transition_from" in spec else "actions_after"
        if field in spec:
            previous = text(spec, field, aid)
            if not actions:
                raise ValueError(f"{aid}.{field} requires actions")
            if previous not in required or any(
                required[aid] in case.claims and required[previous] not in case.claims
                for case in plan.scenarios
            ):
                raise ValueError(
                    f"{aid}.{field} must name a required UI assertion in the same scenario"
                )
            predecessors[aid] = previous
        pickers: set[str] = set()
        for action in actions:
            item = mapping(action, aid)
            known_fields(item, _ACTION_FIELDS, aid)
            if "context_from" in item and "context_from" not in spec:
                raise ValueError(f"{aid}: action context_from requires result context_from")
            method = text(item, "method", aid)
            if method != item["method"] or method not in _ACTIONS:
                raise ValueError(f"{aid}: only click, fill and upload can be required")
            target = text(item, "target", aid)
            if item["method"] == "upload":
                if field not in spec:
                    raise ValueError(f"{aid}: upload requires actions_after or transition_from")
                if target in pickers:
                    raise ValueError(f"{aid}: only one upload per picker in an action window")
                if item.get("context_from", spec.get("context_from")) != spec.get("context_from"):
                    raise ValueError(f"{aid}: upload must share the result browser context")
                pickers.add(target)
    expected = {a.id: a.expected for a in plan.assertions}
    validate_groups(rules, required, expected)
    if scoped:
        _validate_contexts(plan, rules, required, predecessors)
    for aid, rule in rules.items():
        if rule["check"] == "expect_value" and not expected[aid]:
            raise ValueError(f"{aid}: expect_value requires exact plan value")
    consumed: set[str] = set()
    for aid, previous in predecessors.items():
        if "transition_from" in rules[aid]:
            _validate_transition(aid, previous, rules, expected)
            if previous in consumed:
                raise ValueError(f"{aid}.transition_from reuses the initial state {previous}")
            consumed.add(previous)
    checked: set[str] = set()
    for aid in predecessors:
        chain: set[str] = set()
        while aid in predecessors and aid not in checked:
            if aid in chain:
                raise ValueError(f"{aid}: cycle in actions_after or transition_from")
            chain.add(aid)
            aid = predecessors[aid]
        checked.update(chain)
    return dict(rules)


_ActionKey = tuple[str | None, str | None, str | None, str, str]
_Span = tuple[int, int]


def _action_index(
    events: list[dict[str, Any]],
) -> tuple[dict[int, _Span], dict[_ActionKey, list[_Span]]]:
    """Pair steps once per attempt. Retain both ends to exclude straddling actions."""
    spans: dict[int, _Span] = {}
    actions: dict[_ActionKey, list[_Span]] = defaultdict(list)
    opened = {}
    last_edge = -1
    for index, e in enumerate(events):
        if e["kind"] not in ("step.start", "step.end"):
            continue
        previous_edge, last_edge = last_edge, index
        if not e.get("step"):
            continue
        key = (e.get("worker"), e.get("test"), e.get("attempt_id"), e["step"])
        if e["kind"] == "step.start":
            if key not in opened:
                opened[key] = (index, e)
        elif key in opened:
            first, start = opened.pop(key)
            spans[id(start)] = (first, index)
            op = e.get("operation")
            if not isinstance(op, dict) or op.get("method") not in _ACTIONS:
                continue
            method = op["method"]
            if (
                start.get("operation") == {**op, "dispatch": "not_called"}
                and (
                    method != "upload"
                    or (op.get("has_paths") is True and start["operation"].get("has_paths") is True)
                )
                and op.get("producer") == f"testence.dsl.steps.Actions.{method}"
                and op.get("dispatch") == "returned"
                and isinstance(op.get("engine_type"), str)
                and op["engine_type"] in BUILTIN_ENGINE_TYPES
                and e.get("status") == "ok"
                and isinstance(start.get("target"), str)
                and start["target"]
                # A gesture is a leaf. Verify the journal as well as the
                # count so a nested action cannot pass as its parent.
                and first == previous_edge
                and strict_action_metadata(start, e)
            ):
                actions[
                    e.get("worker"), e.get("test"), e.get("attempt_id"), method, start["target"]
                ].append((first, index))
    for entries in actions.values():
        entries.sort()
    return spans, actions


def _resolve_contexts(
    rule: dict[str, Any],
    step: dict[str, Any],
    steps: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    spans: dict[int, _Span],
    stop: int,
) -> dict[str, tuple[str, int]] | str:
    """Map each source check to its engine and first eligible event, or explain rejection."""
    owner = rule["context_from"]
    contexts: dict[str, tuple[str, int]] = {}
    # A rule names one earlier successful check per participant. The
    # source must precede that participant's gesture, not just the result.
    used: set[str] = set()
    for item in (rule, *rule.get("actions", ())):
        ref = item.get("context_from", owner)
        if ref in contexts:
            continue
        source = steps.get(ref)
        span = spans.get(id(source))
        if (
            not source
            or not span
            or span[1] >= stop
            or seen.get(ref, {}).get("outcome") != "passed"
            or any(source.get(k) != step.get(k) for k in ("worker", "test", "attempt_id"))
        ):
            return f"context_from requires an earlier successful UI check {ref}"
        engine = source["operation"].get("browser_context")
        if not isinstance(engine, str) or not engine.strip():
            return f"missing browser context for {ref}"
        if engine in used:
            return f"context_from requires distinct browser contexts for {ref}"
        used.add(engine)
        contexts[ref] = (engine, span[1] + 1)
    if step["operation"].get("browser_context") != contexts[owner][0]:
        return f"UI result differs from the browser context of {owner}"
    return contexts


def _client_writes(events: list[dict[str, Any]]) -> list[int]:
    """Only requests made by the test client, never browser traffic."""
    return [
        i
        for i, event in enumerate(events)
        if event["kind"] == "api.request" and event.get("method") not in READ_ONLY_API_METHODS
    ]


def _action_error(
    rule: dict[str, Any],
    step: dict[str, Any],
    steps: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    spans: dict[int, _Span],
    actions: dict[_ActionKey, list[_Span]],
    events: list[dict[str, Any]],
    writes: Sequence[int] | None = None,
    unreported: dict[int, str] | None = None,
) -> str | None:
    stop = spans.get(id(step))
    if not stop:
        return "missing UI check boundaries"
    cursor = 0
    transition = rule.get("transition_from")
    previous = transition or rule.get("actions_after")
    owner = rule.get("context_from")
    uploads = {a["target"] for a in rule.get("actions", ()) if a["method"] == "upload"}
    context = step["operation"].get("browser_context") if rule.get("together") or uploads else None
    if uploads and (not isinstance(context, str) or not context.strip()):
        return "missing browser context for upload"
    if owner:
        resolved = _resolve_contexts(rule, step, steps, seen, spans, stop[0])
        if isinstance(resolved, str):
            return resolved
        contexts = resolved
        if transition:
            context = contexts[owner][0]
    required_edges: list[int] = []
    first = 0
    if previous:
        anchor = steps.get(previous)
        boundary = spans.get(id(anchor))
        if (
            not anchor
            or not boundary
            or boundary[1] >= stop[0]
            or seen.get(previous, {}).get("outcome") != "passed"
            or (context and anchor["operation"].get("browser_context") != context)
            or any(anchor.get(k) != step.get(k) for k in ("worker", "test", "attempt_id"))
        ):
            prefix = "transition: " if transition else ""
            return f"{prefix}missing earlier successful UI check {previous}"
        cursor = boundary[1] + 1
        first = cursor
    for number, action in enumerate(rule.get("actions", ())):
        if owner:
            ref = action.get("context_from", owner)
            context, earliest = contexts[ref]
            cursor = max(cursor, earliest)
        entries = actions.get(
            (
                step.get("worker"),
                step.get("test"),
                step.get("attempt_id"),
                action["method"],
                action["target"],
            ),
            [],
        )
        pos = bisect_left(entries, (cursor, -1))
        while (
            context
            and pos < len(entries)
            and events[entries[pos][0]]["operation"].get("browser_context") != context
        ):
            pos += 1
        if pos == len(entries) or entries[pos][1] >= stop[0]:
            window = f"after {previous} and before check" if previous else "before check"
            prefix = "transition: " if transition else ""
            actor = f" in the browser context of {ref}" if owner else ""
            return f"{prefix}missing ordered UI action {action['method']} {window}{actor}"
        if not previous and number == 0:
            # Leave fixture setup before the first reviewed gesture outside.
            first = entries[pos][0]
        if transition:
            required_edges.extend(entries[pos])
        cursor = entries[pos][1] + 1
    if transition or uploads:
        edges = iter(required_edges)
        selected: set[str] = set()
        for pos in range(first, stop[0]):
            event = events[pos]
            if event["kind"] not in ("step.start", "step.end", "native.used"):
                continue
            if not transition:
                # A clear or failed second selection invalidates the first.
                op = event.get("operation")
                if (
                    event["kind"] == "step.start"
                    and isinstance(op, dict)
                    and op.get("method") == "upload"
                    and op.get("browser_context") == step["operation"]["browser_context"]
                    and isinstance(event.get("target"), str)
                    and event["target"] in uploads
                ):
                    if event["target"] in selected:
                        return f"multiple selections on the same picker after {previous}"
                    selected.add(event["target"])
                continue
            # Strict transitions require both edges of every DSL step, including
            # untyped navigation, to belong to the approved action sequence.
            if pos != next(edges, None):
                sid = event.get("step")
                label = (
                    f" {sid}"
                    if isinstance(sid, str)
                    and sid.startswith("s")
                    and sid[1:].isdecimal()
                    and len(sid) <= 16
                    else ""
                )
                return f"transition from {transition} contains an unexpected UI step{label}"
        if next(edges, None) is not None:
            return f"transition from {transition} has an incomplete UI step"
    if rule.get("actions"):
        if writes is None:
            writes = _client_writes(events)
        if writes:
            # Include the result check itself. Each interval costs one binary
            # search even when several results share the same first action.
            index = bisect_left(writes, first)
            if index < len(writes) and writes[index] < stop[1]:
                # This diagnostic covers all writes in the interval. Keep
                # unrelated gestures available for independent reporting.
                if unreported:
                    for position in tuple(unreported):
                        if first <= position < stop[1]:
                            del unreported[position]
                interval = (
                    f"after {previous}" if previous else "during the reviewed actions or result"
                )
                return (
                    f"unexpected test API request {interval} (only GET, HEAD and OPTIONS allowed)"
                )
    return None


def ui_plan_errors(run: LoadedRun, plan: PlanSpec) -> list[str]:
    return ui_plan_errors_batch(run, [plan])[0]


def ui_plan_errors_batch(run: LoadedRun, plans: Sequence[PlanSpec]) -> list[list[str]]:
    """Review each plan in input order, including repeated IDs and every test attempt.

    Index the entire ledger once per call. LoadedRun is mutable, so retaining the
    index across calls could reuse evidence that has since been removed.
    """
    if not plans:
        return []
    by_proof: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_case: dict[tuple[str, str], list[Test]] = defaultdict(list)
    owner = RequestOwners().owner
    for event in run.events:
        if proof_id := owner(event).get("proof_id"):
            by_proof[proof_id].append(event)
    for test in run.tests:
        by_case[test.plan_id, test.case_id].append(test)
    return [_review_plan(run.project_id, plan, by_proof, by_case) for plan in plans]


def _review_plan(
    project_id: str,
    plan: PlanSpec,
    by_proof: Mapping[str, list[dict[str, Any]]],
    by_case: Mapping[tuple[str, str], list[Test]],
) -> list[str]:
    rules = ui_rules(plan)
    persistence = persistence_rules(plan)
    errors = []
    if project_id != plan.project_id:
        return ["UI plan belongs to a different project"]
    for cid in sorted(missing_ui_claims(plan)):
        errors.append(f"{cid}: approved UI claim has no required UI assertion")
    needs_actions = any(rule.get("actions") or "context_from" in rule for rule in rules.values())
    for case in plan.scenarios:
        specs = [a for a in plan.assertions if a.required and a.claim_id in case.claims]
        if not any(a.oracle == "ui" for a in specs):
            errors.append(f"{case.id}: approved scenario has no required UI assertion")
        tests = by_case.get((plan.id, case.id), [])
        if not tests:
            errors.append(f"{case.id}: missing approved UI scenario")
        for test in tests:
            events = by_proof.get(test.proof_id, [])
            starts = [e for e in events if e["kind"] == "test.start"]
            if len(starts) != 1 or starts[0].get("plan_digest") != plan.digest:
                errors.append(f"{test.nodeid}: missing or changed approved UI plan")
                continue
            integrity = attempt_evidence_error(events, starts[0])
            if integrity:
                errors.append(f"{test.nodeid}: {integrity}")
            seen = {
                e["assertion_id"]: e
                for e in events
                if e["kind"] == "assertion" and isinstance(e.get("assertion_id"), str)
            }
            terminal = next((e for e in reversed(events) if e["kind"] == "test.end"), {})
            if terminal.get("status") in ("skipped", "aborted", "not_run"):
                errors.append(f"{test.nodeid}: approved UI scenario ended as {terminal['status']}")
            interrupted: dict[str, dict[str, Any]] = {}
            action_writes: dict[int, str] = {}
            rejected: dict[str, str] = {}
            steps = ui_steps(
                events, interrupted=interrupted, action_writes=action_writes, rejected=rejected
            )
            declared = {
                item["id"]: item
                for item in starts[0].get("assertions") or ()
                if isinstance(item, dict) and isinstance(item.get("id"), str)
            }
            if persistence:
                complete = {
                    a.id: persistence[a.id].declaration() for a in specs if a.id in persistence
                }
                if complete:
                    for aid, declaration in complete.items():
                        if declared.get(aid, {}).get("persistence") != declaration:
                            errors.append(
                                f"{test.nodeid} / {aid}: missing or changed persistence rule"
                            )
                    for aid, reason in persistence_errors(events, complete, steps).items():
                        errors.append(f"{test.nodeid} / {aid}: unverified persistence: {reason}")
            # Keep chronology for later windows without accepting an interrupted
            # check as evidence or losing the specific API diagnostic below.
            boundaries = steps | interrupted if interrupted else steps
            index = _action_index(events) if needs_actions else None
            writes = _client_writes(events) if needs_actions else ()
            for spec in specs:
                observation = seen.get(spec.id, {})
                label = f"{test.nodeid} / {spec.id}"
                item = declared.get(spec.id, {})
                if (
                    item.get("required", True) is not True
                    or item.get("claim_id") != spec.claim_id
                    or item.get("oracle") != spec.oracle
                ):
                    errors.append(f"{label}: missing or changed required assertion declaration")
                if spec.id in interrupted:
                    errors.append(f"{label}: unexpected test API request during UI check")
                if (
                    observation.get("outcome") != "passed"
                    or observation.get("claim_id") != spec.claim_id
                    or observation.get("oracle_kind") != spec.oracle
                ):
                    errors.append(f"{label}: missing approved {spec.oracle} proof")
                    continue
                if spec.oracle != "ui" or spec.id in interrupted:
                    continue
                step = steps.get(spec.id)
                if not step and spec.id in rejected:
                    errors.append(f"{label}: {rejected[spec.id]}")
                    continue
                rule = rules.get(spec.id)
                if (
                    not step
                    and rule
                    and "together" not in rule
                    and rule["check"] in ("expect_enabled", "expect_disabled")
                ):
                    errors.append(f"{label}: missing matching enabled state")
                    continue
                if not step or step["operation"]["engine_type"] not in BUILTIN_ENGINE_TYPES:
                    errors.append(f"{label}: no bound UI check from an approved browser engine")
                    continue
                if not rule:
                    continue
                if "together" in rule:
                    op = step["operation"]
                    expected = observation["expected"]
                    if (
                        op["method"] != "expect_together"
                        or op.get("together") != rule["together"]
                        or expected.get("check") != rule["check"]
                        or expected.get("target") != rule["target"]
                    ):
                        errors.append(f"{label}: missing approved simultaneous UI proof")
                        continue
                elif (
                    step["operation"]["method"] != rule["check"] or step["target"] != rule["target"]
                ):
                    errors.append(f"{label}: UI check or target differs from the approved plan")
                if rule["check"] == "expect_text":
                    expected = observation["expected"]
                    if expected.get("exact") is not True or (
                        spec.expected is not None and expected.get("text") != spec.expected
                    ):
                        errors.append(f"{label}: expected exact plan text")
                    if rule.get("unique") and expected.get("unique") is not True:
                        errors.append(f"{label}: missing unique text proof")
                if rule["check"] == "expect_value":
                    if (
                        observation["expected"].get("value_from_plan") is not True
                        or item.get("expected") != spec.expected
                    ):
                        errors.append(f"{label}: expected exact plan value")
                if index and (rule.get("actions") or "context_from" in rule):
                    error = _action_error(
                        rule, step, boundaries, seen, *index, events, writes, action_writes
                    )
                    if error:
                        errors.append(f"{label}: {error}")
            # Prefer the per-assertion window diagnostic when available.
            # Even plans without an action rule cannot approve an injected write.
            if action_writes:
                methods = ", ".join(sorted(set(action_writes.values())))
                errors.append(
                    f"{test.nodeid}: unexpected test API request during UI action: {methods}"
                )
    return errors
