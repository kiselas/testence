"""Additional CI coverage checks against a separately reviewed UI plan."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, NamedTuple

from ._outcome_labels import OutcomeLabels
from .assurance import (
    UI_CHECKS,
    UI_READ_METHODS,
    StepTimeline,
    assertion_inventory,
    attempt_scope,
    index_ui_attempt,
    strict_action_metadata,
)
from .contracts._validation import known_fields, mapping, text
from .contracts.plan import AssertionSpec, PlanSpec, Scenario
from .engine import BUILTIN_ENGINE_TYPES
from .evidence.reconcile import RequestOwners
from .export import LoadedRun, Test
from .identity import PYTEST_PROOF_ERROR, AttemptKey, attempt_coordinates, invalid_pytest_proof
from .persistence import persistence_errors, persistence_rules
from .table import declaration as table_declaration
from .table import validate as validate_table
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
_TABLE_FIELDS = _RULE_FIELDS | {"columns", "rows"}
_ACTION_FIELDS = {"method", "target", "context_from"}
_SELECT_FIELDS = _ACTION_FIELDS | {"by"}
_ORDERED_METHODS = ("click", "fill", "select", "upload")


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
    scopes: defaultdict[str, set[int]],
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
                or not scopes[required[aid]] <= scopes[required[ref]]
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


def _claim_scopes(plan: PlanSpec) -> defaultdict[str, set[int]]:
    # Every scenario using a result must also declare the referenced claim.
    # Use ordinals so even two cases with identical claim lists stay distinct.
    scopes: defaultdict[str, set[int]] = defaultdict(set)
    for i, case in enumerate(plan.scenarios):
        for claim in case.claims:
            scopes[claim].add(i)
    return scopes


def ui_rules(plan: PlanSpec) -> dict[str, Any]:
    """Optional exact action and result constraints, keyed by required UI assertion."""
    rules = mapping((plan.extensions or {}).get("x-testence-ui", {}), "x-testence-ui")
    if type(rules) is dict and not rules:
        return {}
    required = {a.id: a.claim_id for a in plan.assertions if a.required and a.oracle == "ui"}
    known_fields(rules, set(required), "x-testence-ui")
    scopes = None
    predecessors: dict[str, str] = {}
    scoped = False
    grouped = False
    for aid, raw in rules.items():
        spec = mapping(raw, aid)
        check = text(spec, "check", aid)
        known_fields(spec, _TABLE_FIELDS if check == "expect_table" else _RULE_FIELDS, aid)
        if check not in _DOM_CHECKS and not (check == "expect_count" and "together" in spec):
            raise ValueError(f"{aid}: expected a DOM check")
        if "unique" in spec and (spec["check"] != "expect_text" or spec["unique"] is not True):
            raise ValueError(f"{aid}.unique requires expect_text and literal true")
        text(spec, "target", aid)
        if check == "expect_table":
            validate_table(aid, spec)
        if "context_from" in spec:
            scoped = True
        if "together" in spec:
            grouped = True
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
            if scopes is None:
                scopes = _claim_scopes(plan)
            if previous not in required or not scopes[required[aid]] <= scopes[required[previous]]:
                raise ValueError(
                    f"{aid}.{field} must name a required UI assertion in the same scenario"
                )
            predecessors[aid] = previous
        pickers: set[str] = set()
        for action in actions:
            item = mapping(action, aid)
            method = item.get("method")
            known_fields(item, _SELECT_FIELDS if method == "select" else _ACTION_FIELDS, aid)
            if "context_from" in item and "context_from" not in spec:
                raise ValueError(f"{aid}: action context_from requires result context_from")
            if method not in _ORDERED_METHODS:
                raise ValueError(f"{aid}: only click, fill, select and upload can be required")
            if method == "select" and item.get("by") not in ("value", "label"):
                raise ValueError(f"{aid}: select requires by=value or by=label")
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
    if grouped:
        validate_groups(rules, required, expected)
    if scoped:
        if scopes is None:
            scopes = _claim_scopes(plan)
        _validate_contexts(scopes, rules, required, predecessors)
    for aid, rule in rules.items():
        if rule["check"] == "expect_table" and expected[aid] is not None:
            raise ValueError(f"{aid}: declare the expected cells only in rows")
        if rule["check"] == "expect_value" and not expected[aid]:
            raise ValueError(f"{aid}: expect_value requires exact plan value")
    if not predecessors:
        return dict(rules)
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


_ActionKey = tuple[str, str]
_Span = tuple[int, int]


class _ActionIndex(NamedTuple):
    spans: dict[int, _Span]
    actions: dict[_ActionKey, list[_Span]]
    writes: list[tuple[int, int]]
    single_attempt: bool


def _action_index(
    events: list[dict[str, Any]], timeline: StepTimeline, *, single_attempt: bool
) -> _ActionIndex:
    """Reuse the UI stack's offsets. Only a fully validated attempt can skip scope checks."""
    spans: dict[int, _Span] = {}
    actions: dict[_ActionKey, list[_Span]] = defaultdict(list)
    for pair in timeline.pairs:
        start, end = events[pair[0]], events[pair[1]]
        op = end.get("operation")
        if not isinstance(op, dict) or op.get("method") not in _ORDERED_METHODS:
            spans[id(start)] = pair
            continue
        method = op["method"]
        if method == "select" and op.get("by") not in ("value", "label"):
            continue
        if (
            start.get("operation") == {**op, "dispatch": "not_called"}
            and op.get("producer") == f"testence.dsl.steps.Actions.{method}"
            and op.get("dispatch") == "returned"
            and isinstance(op.get("engine_type"), str)
            and op["engine_type"] in BUILTIN_ENGINE_TYPES
            and end.get("status") == "ok"
            and isinstance(start.get("target"), str)
            and start["target"]
            and pair[0] not in timeline.nested
            and strict_action_metadata(start, end)
            and (
                method != "upload"
                or (op.get("has_paths") is True and start["operation"].get("has_paths") is True)
            )
        ):
            actions[method, start["target"]].append(pair)
    # Pairs arrive in closing order. Nested gestures may open in the opposite order.
    for entries in actions.values():
        entries.sort()
    return _ActionIndex(spans, actions, timeline.writes, single_attempt)


def _same_attempt(first: dict[str, Any], other: dict[str, Any]) -> bool:
    return attempt_scope(first) == attempt_scope(other)


def _binding_error(
    rule: dict[str, Any], step: dict[str, Any], observation: dict[str, Any]
) -> str | None:
    op = step["operation"]
    if "together" in rule:
        expected = observation["expected"]
        if (
            op["method"] != "expect_together"
            or op.get("together") != rule["together"]
            or expected.get("check") != rule["check"]
            or expected.get("target") != rule["target"]
        ):
            return "missing approved simultaneous UI proof"
    elif op["method"] != rule["check"] or step["target"] != rule["target"]:
        return "UI check or target differs from the approved plan"
    elif rule["check"] == "expect_table" and observation["expected"] != table_declaration(rule):
        return "table differs from the approved plan"
    return None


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
            or not _same_attempt(source, step)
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


class _ActionGap(NamedTuple):
    message: str
    kind: str
    value: str
    earlier_failure: bool = False


def _action_error(
    rule: dict[str, Any],
    step: dict[str, Any],
    steps: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    index: _ActionIndex,
    events: list[dict[str, Any]],
    *,
    failed_check: bool = False,
    unreported: dict[int, str] | None = None,
) -> str | _ActionGap | None:
    spans, actions, writes, single_attempt = index
    stop = spans.get(id(step))
    if not stop:
        return None if failed_check else "missing UI check boundaries"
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
            return None if failed_check else resolved
        contexts = resolved
        if transition:
            context = contexts[owner][0]
    required_edges: list[int] = []
    scope = None if single_attempt else attempt_scope(step)
    first = None
    if previous:
        anchor = steps.get(previous)
        boundary = spans.get(id(anchor))
        earlier = (
            anchor is not None
            and boundary is not None
            and boundary[1] < stop[0]
            and (not context or anchor["operation"].get("browser_context") == context)
            and (single_attempt or attempt_scope(anchor) == scope)
        )
        prior_outcome = seen.get(previous, {}).get("outcome")
        if not earlier or prior_outcome != "passed":
            # A failed prerequisite is already reported. It cannot establish
            # where a missing action should have occurred on a failed result.
            if failed_check:
                return None
            prefix = "transition: " if transition else ""
            return _ActionGap(
                f"{prefix}missing earlier successful UI check {previous}",
                "prerequisite",
                previous,
                earlier and prior_outcome == "failed",
            )
        assert boundary is not None
        cursor = boundary[1] + 1
        first = cursor
    for action in rule.get("actions", ()):
        if owner:
            ref = action.get("context_from", owner)
            context, earliest = contexts[ref]
            cursor = max(cursor, earliest)
        entries = actions.get((action["method"], action["target"]), [])
        pos = bisect_left(entries, (cursor, -1))
        while pos < len(entries) and entries[pos][1] < stop[0]:
            start, end = entries[pos]
            op = events[start]["operation"]
            if (
                (not context or op.get("browser_context") == context)
                and (action["method"] != "select" or op.get("by") == action["by"])
                and (
                    single_attempt
                    or attempt_scope(events[start]) == scope == attempt_scope(events[end])
                )
            ):
                break
            pos += 1
        if pos == len(entries) or entries[pos][1] >= stop[0]:
            window = f"after {previous} and before check" if previous else "before check"
            prefix = "transition: " if transition else ""
            actor = f" in the browser context of {ref}" if owner else ""
            return _ActionGap(
                f"{prefix}missing ordered UI action {action['method']} {window}{actor}",
                "missing_action",
                action["method"],
            )
        if first is None:
            first = entries[pos][0]
        if transition:
            required_edges.extend(entries[pos])
        cursor = entries[pos][1] + 1
    # Protect the whole approved window, including the gap after the last
    # gesture. ui_steps separately handles writes inside the result check.
    if writes and first is not None:
        write_pos = bisect_left(writes, (first, 0))
        if write_pos < len(writes) and writes[write_pos][0] < stop[0]:
            if unreported:
                for position in tuple(unreported):
                    if first <= position < stop[0]:
                        del unreported[position]
            return (
                "unexpected test API request during reviewed UI actions"
                f" (api.request #{writes[write_pos][1]} in attempt)"
            )
    if transition or uploads:
        assert first is not None
        # A previous screen or an earlier click cannot supply half of a change.
        # Match both edges of every DSL step, including untyped navigation.
        # API reads, notes and other non-step events are not UI gestures.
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
    return None


def ui_plan_errors(run: LoadedRun, plan: PlanSpec) -> list[str]:
    return ui_plan_errors_batch(run, [plan])[0]


def ui_plan_errors_batch(
    run: LoadedRun, plans: Sequence[PlanSpec], *, diagnostics: list[dict[str, Any]] | None = None
) -> list[list[str]]:
    """Review each plan in input order, including repeated IDs and every test attempt.

    Index the entire ledger once per call. LoadedRun is mutable, so retaining the
    index across calls could reuse evidence that has since been removed.
    If requested, append one diagnostic breakdown per plan in the same order.
    """
    return review_ui_plans(run, plans, OutcomeLabels(run), diagnostics=diagnostics)


_EACH_ERRORS = {
    "each_count",
    "each_worker",
    "each_selection",
    "each_mode",
    "each_unexpected",
    "each_handoff",
}
_LOAD_ERRORS = {
    "load_mode",
    "load_worker",
    "load_workers",
    "load_count",
    "load_selection",
    "load_inventory",
    "load_owner",
    "load_unexpected",
    "load_identity",
}
_XDIST_ERRORS = {"xdist_start", "xdist_end", "xdist_owner", "xdist_sequence"}
_RETRY_ERRORS = {"retry_count", "invalid_retry", "incomplete_retry"}


def _run_evidence_issues(run: LoadedRun) -> list[str]:
    # A missing worker or retry may leave no specific test to report.
    # Only emit known codes, never raw ledger diagnostics.
    observed = {
        code for issue in run.integrity_errors if isinstance(code := issue.get("code"), str)
    }
    each = sorted(_EACH_ERRORS & observed)
    if any(code.startswith("each_") and code not in _EACH_ERRORS for code in observed):
        each.append("other")
    shared = sorted(_LOAD_ERRORS & observed)
    if any(code.startswith("load_") and code not in _LOAD_ERRORS for code in observed):
        shared.append("other")
    shards = sorted(_XDIST_ERRORS & observed)
    if any(code.startswith("xdist_") and code not in _XDIST_ERRORS for code in observed):
        shards.append("other")
    retries = sorted(_RETRY_ERRORS & observed)
    errors = []
    if each:
        errors.append(f"run: incomplete xdist each worker evidence ({', '.join(each)})")
    if shared:
        errors.append(f"run: inconsistent shared xdist collections ({', '.join(shared)})")
    if shards:
        errors.append(f"run: invalid xdist ledgers ({', '.join(shards)})")
    if retries:
        errors.append(f"run: inconsistent pytest retry evidence ({', '.join(retries)})")
    return errors


_Issue = str | tuple[Test, str] | tuple[Test, str, dict[str, Any]]


def _detail(kind: str, aid: str, observation: dict[str, Any]) -> dict[str, Any]:
    detail: dict[str, Any] = {"kind": kind, "assertion_id": aid}
    step = observation.get("step")
    if (
        isinstance(step, str)
        and len(step) <= 16
        and step.startswith("s")
        and step.isascii()
        and step[1:].isdecimal()
    ):
        detail["step"] = step
    return detail


def _failure_matches(
    spec: AssertionSpec,
    observation: dict[str, Any],
    steps: dict[str, dict[str, Any]],
    rules: dict[str, dict[str, Any]],
) -> bool:
    if spec.oracle != "ui":
        return True
    step = steps.get(spec.id)
    if not step or step["operation"]["engine_type"] not in BUILTIN_ENGINE_TYPES:
        return False
    rule = rules.get(spec.id)
    return not rule or _binding_error(rule, step, observation) is None


def _breakdown(issues: list[_Issue]) -> dict[str, Any]:
    """Link by attempt object and approved ID, never by label or message text."""
    counts = dict(recorded_failure=0, prerequisite=0, missing_action=0, other=0)
    findings: list[dict[str, Any]] = []
    failures: dict[tuple[int, str], int] = {}
    links: list[tuple[dict[str, Any], tuple[int, str]]] = []
    for number, issue in enumerate(issues, 1):
        if isinstance(issue, str) or len(issue) == 2:
            counts["other"] += 1
            continue
        test, _, detail = issue
        counts[detail["kind"]] += 1
        row: dict[str, Any] = {"error_number": number, **detail}
        findings.append(row)
        if detail["kind"] == "recorded_failure":
            failures[id(test), detail["assertion_id"]] = number
        elif detail.get("prior_outcome") == "failed":
            links.append((row, (id(test), detail["requires"])))
    # The plan may declare the prerequisite after the dependent assertion.
    for row, key in links:
        if key in failures:
            row["requires_error_number"] = failures[key]
        else:
            row.pop("prior_outcome")
    return {"counts": counts, "findings": findings}


def review_ui_plans(
    run: LoadedRun,
    plans: Sequence[PlanSpec],
    labels: OutcomeLabels,
    *,
    diagnostics: list[dict[str, Any]] | None = None,
) -> list[list[str]]:
    if not plans:
        return []
    issues = _plan_issues(run, plans)
    if run.integrity_errors and (errors := _run_evidence_issues(run)):
        for plan, group in zip(plans, issues, strict=True):
            if plan.project_id == run.project_id:
                group.extend(errors)
    # Keep test objects separate from literal messages until all plans have
    # been checked. User-controlled names must never act as placeholders.
    requested = {
        issue[0].proof_id for group in issues for issue in group if isinstance(issue, tuple)
    }
    if requested:
        labels.prepare(requested)
    if diagnostics is not None:
        diagnostics.extend(_breakdown(group) for group in issues)
    return [
        [issue if isinstance(issue, str) else labels(issue[0]) + issue[1] for issue in group]
        for group in issues
    ]


def _unstarted(
    tests: list[Test],
    orphan_writes: set[tuple[str, ...]],
    collections: list[dict[str, Any]],
    run: LoadedRun,
) -> tuple[dict[tuple[str, str], list[str | tuple[Test, str]]], bool]:
    """Use collection only to report a missing start, never as executed proof."""
    issues: dict[tuple[str, str], list[str | tuple[Test, str]]] = defaultdict(list)
    missing: dict[tuple[str, ...], Test] = {
        (t.project_id, t.case_id, t.variant_id, t.nodeid): t for t in tests
    }
    bindings: dict[tuple[str, ...], set[tuple[str, str]]] = defaultdict(set)
    reason = ": missing UI attempt start"
    if any(error.get("code") == "manifest_shards" for error in run.integrity_errors):
        reason += " (worker ledgers do not match the manifest)"
    for collection in collections:
        if not isinstance(collection["cases"], list):
            continue
        for case in collection["cases"]:
            if not isinstance(case, dict) or not isinstance(plan := case.get("plan"), dict):
                continue
            key = tuple(str(case.get(k)) for k in ("project_id", "case_id", "variant_id", "nodeid"))
            if (
                (key in missing or key in orphan_writes)
                and plan.get("id")
                and case.get("plan_digest")
            ):
                bindings[key].add((str(plan.get("id")), str(case.get("plan_digest"))))
    for key, candidates in bindings.items():
        for binding in candidates:
            if len(candidates) != 1:
                issues[binding].append("ambiguous UI plan for an attempt without a recorded start")
                continue
            if key in missing:
                issues[binding].append((missing[key], reason))
            if key in orphan_writes:
                issues[binding].append("test API write without a matching active worker attempt")
    return issues, not orphan_writes.issubset(bindings)


def reviewed_ui_failures(run: LoadedRun, plan: PlanSpec) -> set[tuple[AttemptKey, str]]:
    """Only credit bound mismatches that followed the approved UI actions."""
    eligible: set[tuple[AttemptKey, str]] = set()
    if not run.integrity_errors:
        _plan_issues(run, [plan], eligible=eligible)
    return eligible


def _plan_issues(
    run: LoadedRun,
    plans: Sequence[PlanSpec],
    *,
    eligible: set[tuple[AttemptKey, str]] | None = None,
) -> list[list[_Issue]]:
    """Release the full event index before resolving diagnostic addresses."""
    by_proof: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_case: dict[tuple[str, str], list[Test]] = defaultdict(list)
    recorded: dict[tuple[str, str], set[str]] = defaultdict(set)
    owners = RequestOwners()
    misbound_writes: set[str] = set()
    late: set[str] = set()
    late_after: dict[str, set[int]] = defaultdict(set)
    orphan_writes: set[tuple[str, ...]] = set()
    collections: list[dict[str, Any]] = []
    for event in run.events:
        kind = event.get("kind")
        proof_id = event.get("proof_id")
        binding = owners.owner(event)
        if kind == "api.request" and event.get("method") in UI_READ_METHODS:
            proof_id = binding.get("proof_id")
        elif kind == "api.request":
            # A broken client binding must not hide a write or charge it to
            # another worker. Do not repair the event or use it as evidence.
            owner = binding.get("proof_id") if binding is not event else None
            if (
                not owner
                and proof_id
                and any(start.get("proof_id") == proof_id for start in owners.active.values())
            ):
                # Missing test.start on one worker. Never insert its write
                # into an overlapping action on a different worker.
                orphan_writes.add(
                    (
                        str(event.get("project_id")),
                        str(event.get("case_id")),
                        str(event.get("variant_id")),
                        str(event.get("nodeid") or event.get("test")),
                    )
                )
                continue
            if proof_id != owner:
                # The previous callback can arrive in the gap between
                # attempts or after the next occupant has already started.
                if proof_id and any(
                    e["kind"] == "test.start" and _same_attempt(e, event)
                    for e in by_proof.get(proof_id, ())
                ):
                    late.add(proof_id)
                    if owner:
                        # Keep the old callback out of the next attempt's
                        # evidence. Its position can still disprove isolation
                        # between a browser click and a persistence check.
                        late_after[owner].add(len(by_proof[owner]) - 1)
                    continue
                if owner:
                    misbound_writes.add(owner)
                    # Preserve the write in the original window for independent
                    # persistence review, never as positive evidence.
                    proof_id = owner
        if proof_id:
            by_proof[proof_id].append(event)
            if kind == "test.start" and isinstance(event.get("plan"), dict):
                recorded[str(event["plan"].get("id")), str(event.get("case_id"))].add(proof_id)
        elif kind == "collection.end" and event.get("cases"):
            collections.append(event)
    unbound = []
    for test in run.tests:
        by_case[test.plan_id, test.case_id].append(test)
        if not test.plan_id and not test.start:
            unbound.append(test)
    results = [
        _review_plan(
            run.project_id,
            plan,
            by_proof,
            by_case,
            recorded,
            run.run_id,
            bool(collections),
            misbound_writes,
            late,
            late_after,
            eligible=eligible,
        )
        for plan in plans
    ]
    if unbound or orphan_writes:
        missing, unattributed = _unstarted(unbound, orphan_writes, collections, run)
        for plan, issues in zip(plans, results, strict=True):
            issues.extend(missing.get((plan.id, plan.digest), []))
            if unattributed:
                issues.append("run contains a test API write with no verifiable collection binding")
                if eligible is not None:
                    eligible.clear()
    return results


def _scenario_specs(plan: PlanSpec) -> Iterator[tuple[Scenario, list[AssertionSpec]]]:
    """Keep declaration order across shared claims without scanning the plan per case."""
    if len(plan.scenarios) == 1:
        case = plan.scenarios[0]
        claims = set(case.claims)
        yield case, [a for a in plan.assertions if a.required and a.claim_id in claims]
        return
    positions: dict[str, list[int]] = defaultdict(list)
    for i, spec in enumerate(plan.assertions):
        if spec.required:
            positions[spec.claim_id].append(i)
    for case in plan.scenarios:
        indices = sorted(i for claim in set(case.claims) for i in positions.get(claim, ()))
        yield case, [plan.assertions[i] for i in indices]


def _review_plan(
    project_id: str,
    plan: PlanSpec,
    by_proof: Mapping[str, list[dict[str, Any]]],
    by_case: Mapping[tuple[str, str], list[Test]],
    recorded: Mapping[tuple[str, str], set[str]],
    run_id: str,
    collected: bool,
    misbound_writes: set[str],
    late: set[str],
    late_after: Mapping[str, set[int]],
    *,
    eligible: set[tuple[AttemptKey, str]] | None = None,
) -> list[_Issue]:
    rules = ui_rules(plan)
    persistence = persistence_rules(plan)
    errors: list[_Issue] = []
    if project_id != plan.project_id:
        return ["UI plan belongs to a different project"]
    for cid in sorted(missing_ui_claims(plan)):
        errors.append(f"{cid}: approved UI claim has no required UI assertion")
    needs_actions = any(rule.get("actions") or "context_from" in rule for rule in rules.values())
    for case, specs in _scenario_specs(plan):
        if not any(a.oracle == "ui" for a in specs):
            errors.append(f"{case.id}: approved scenario has no required UI assertion")
        tests = by_case.get((plan.id, case.id), [])
        if not tests:
            errors.append(f"{case.id}: missing approved UI scenario")
            continue
        covered = {test.proof_id for test in tests}
        duplicate_proof = len(covered) != len(tests)
        if duplicate_proof:
            errors.append(f"{case.id}: repeated proof across approved UI attempts")
        # A recorded retry can be folded under its final result by LoadedRun.
        for test in tests:
            for retry in test.reruns:
                if retry.variant_id == test.variant_id and any(
                    e["kind"] == "test.end" and e.get("rerun") is True
                    for e in by_proof.get(retry.proof_id, ())
                ):
                    covered.add(retry.proof_id)
                    if retry.proof_id in misbound_writes:
                        errors.append(
                            f"{case.id}: test API write does not match the active UI attempt"
                        )
        if late and not late.isdisjoint(covered):
            errors.append(f"{case.id}: test API write without a matching active worker attempt")
        if recorded.get((plan.id, case.id), set()) - covered:
            errors.append(f"{case.id}: missing recorded UI attempt in report")
        for test in tests:
            if eligible is not None and test.assurance != "violated":
                continue
            before_attempt = len(errors)
            events = by_proof.get(test.proof_id, [])
            starts = [e for e in events if e["kind"] == "test.start"]
            if len(starts) != 1 or starts[0].get("plan_digest") != plan.digest:
                errors.append((test, ": missing or changed approved UI plan"))
                continue
            start = starts[0]
            if test.proof_id in misbound_writes:
                errors.append((test, ": test API write does not match the active UI attempt"))
            if invalid_pytest_proof(start, run_id, collected=collected):
                errors.append((test, f": {PYTEST_PROOF_ERROR}"))
            if (
                test.project_id != start.get("project_id")
                or test.case_id != start.get("case_id")
                or test.variant_id != start.get("variant_id")
                or test.attempt_id != start.get("attempt_id")
                or test.parameters != start.get("parameters", {})
                or not isinstance(start.get("plan"), dict)
                or start["plan"].get("id") != plan.id
            ):
                errors.append((test, ": report does not match the recorded UI attempt"))
            declared, problem = assertion_inventory(starts[0])
            if problem:
                errors.append((test, f": {problem}"))
            interrupted: dict[str, dict[str, Any]] = {}
            rejected: dict[str, str] = {}
            action_writes: dict[int, str] = {}
            timeline = StepTimeline() if needs_actions else None
            evidence, steps = index_ui_attempt(
                events,
                starts[0],
                interrupted=interrupted,
                rejected=rejected,
                timeline=timeline,
                action_writes=action_writes,
            )
            if evidence.error and not (
                evidence.error == "test API request belongs to a different attempt"
                and test.proof_id in misbound_writes
            ):
                errors.append((test, f": {evidence.error}"))
            seen = {key: items[-1] for key, items in evidence.observed.items()}
            terminal = next((e for e in reversed(events) if e["kind"] == "test.end"), {})
            if terminal.get("status") in ("skipped", "aborted", "not_run"):
                errors.append((test, f": approved UI scenario ended as {terminal['status']}"))
            bound_attempt = (
                len(errors) == before_attempt and not duplicate_proof and test.proof_id not in late
            )
            if eligible is not None:
                # A negative may stop on the intended mismatch. Later, unrelated
                # assertions need not run, but every prerequisite must hold.
                if bound_attempt and not action_writes and test.proof_id not in late_after:
                    key = attempt_coordinates(start) or test.nodeid
                    failures = _control_failures(
                        specs, rules, declared, seen, steps, events, timeline
                    )
                    eligible.update((key, aid) for aid in failures)
                continue
            if persistence:
                complete = {
                    a.id: persistence[a.id].declaration() for a in specs if a.id in persistence
                }
                if complete:
                    for aid, declaration in complete.items():
                        if declared.get(aid, {}).get("persistence") != declaration:
                            errors.append((test, f" / {aid}: missing or changed persistence rule"))
                    failures_by_id = persistence_errors(
                        events, complete, steps, late_after=late_after.get(test.proof_id)
                    )
                    for aid, reason in failures_by_id.items():
                        errors.append((test, f" / {aid}: unverified persistence: {reason}"))
            # Retain chronology for later action windows, never as proof.
            boundaries = steps | interrupted if interrupted else steps
            index = (
                _action_index(events, timeline, single_attempt=evidence.error is None)
                if timeline is not None
                else None
            )
            first_failure = None
            for spec in specs:
                observation = seen.get(spec.id, {})
                item = declared.get(spec.id, {})
                approved = (
                    item.get("required", True) is True
                    and item.get("claim_id") == spec.claim_id
                    and item.get("oracle") == spec.oracle
                )
                if not approved:
                    errors.append((test, f" / {spec.id}: missing or changed approved declaration"))
                if spec.id in interrupted:
                    errors.append(
                        (test, f" / {spec.id}: unexpected test API request during UI check")
                    )
                if spec.id in rejected:
                    errors.append((test, f" / {spec.id}: {rejected[spec.id]}"))
                    # Preserve the reason for the broken stack and also identify
                    # the missing gesture. These offsets cannot earn proof or
                    # structured failure credit, even for an intended negative.
                    if (
                        bound_attempt
                        and approved
                        and timeline is not None
                        and timeline.diagnostic_steps
                        and index is not None
                        and (closed := timeline.diagnostic_steps.get(spec.id))
                        and (check_rule := rules.get(spec.id))
                        and check_rule.get("actions")
                        and not _binding_error(check_rule, closed, observation)
                    ):
                        gap = _action_error(
                            check_rule, closed, timeline.diagnostic_steps, seen, index, events
                        )
                        if isinstance(gap, _ActionGap) and gap.kind == "missing_action":
                            errors.append((test, f" / {spec.id}: {gap.message}"))
                    continue
                matches = (
                    observation.get("claim_id") == spec.claim_id
                    and observation.get("oracle_kind") == spec.oracle
                )
                failed = observation.get("outcome") == "failed"
                if not matches or observation.get("outcome") != "passed":
                    message = f" / {spec.id}: missing approved {spec.oracle} proof"
                    if (
                        matches
                        and failed
                        and bound_attempt
                        and approved
                        and _failure_matches(spec, observation, steps, rules)
                    ):
                        # The inventory is in plan order. The observation index
                        # retains event order and this attempt has no duplicate IDs.
                        if first_failure is None:
                            first_failure = next(
                                aid
                                for aid, event in seen.items()
                                if event.get("outcome") == "failed"
                            )
                        detail = _detail("recorded_failure", spec.id, observation)
                        detail["first_in_attempt"] = spec.id == first_failure
                        errors.append((test, message, detail))
                    else:
                        errors.append((test, message))
                    # Only a bound mismatch can establish an independent action window.
                    if not matches or not failed or not rules.get(spec.id, {}).get("actions"):
                        continue
                if spec.oracle != "ui":
                    continue
                step = boundaries.get(spec.id)
                if not step or step["operation"]["engine_type"] not in BUILTIN_ENGINE_TYPES:
                    if not failed:
                        errors.append(
                            (
                                test,
                                f" / {spec.id}: no bound UI check from an approved browser engine",
                            )
                        )
                    continue
                rule = rules.get(spec.id)
                if not rule:
                    continue
                binding = _binding_error(rule, step, observation)
                if failed:
                    if (
                        binding
                        or step["step"] != observation.get("step")
                        or not _same_attempt(step, starts[0])
                    ):
                        continue
                elif binding:
                    errors.append((test, f" / {spec.id}: {binding}"))
                    if "together" in rule:
                        continue
                for reason in _expectation_errors(rule, spec, item, observation):
                    errors.append((test, f" / {spec.id}: {reason}"))
                if index and (rule.get("actions") or "context_from" in rule):
                    error = _action_error(
                        rule,
                        step,
                        boundaries,
                        seen,
                        index,
                        events,
                        failed_check=failed,
                        unreported=action_writes,
                    )
                    if isinstance(error, _ActionGap):
                        message = f" / {spec.id}: {error.message}"
                        if not bound_attempt or not approved or spec.id not in steps or binding:
                            errors.append((test, message))
                            continue
                        detail = _detail(error.kind, spec.id, observation)
                        detail["requires" if error.kind == "prerequisite" else "method"] = (
                            error.value
                        )
                        if error.earlier_failure and error.value in steps:
                            detail["prior_outcome"] = "failed"
                        errors.append((test, message, detail))
                    elif error:
                        if test.proof_id not in misbound_writes or not error.startswith(
                            "unexpected test API request during reviewed UI actions"
                        ):
                            errors.append((test, f" / {spec.id}: {error}"))
            if action_writes:
                methods = ", ".join(sorted(set(action_writes.values())))
                errors.append((test, f": unexpected test API request during UI action: {methods}"))
    return errors


def _expectation_errors(
    rule: dict[str, Any],
    spec: AssertionSpec,
    item: dict[str, Any],
    observation: dict[str, Any],
) -> tuple[str, ...]:
    errors: tuple[str, ...] = ()
    check = rule["check"]
    expected = observation["expected"]
    if check == "expect_text":
        if expected.get("exact") is not True or (
            spec.expected is not None and expected.get("text") != spec.expected
        ):
            errors = ("expected exact plan text",)
        if rule.get("unique") and expected.get("unique") is not True:
            errors += ("missing unique text proof",)
    elif check == "expect_value":
        if expected.get("value_from_plan") is not True or item.get("expected") != spec.expected:
            errors = ("expected exact plan value",)
    elif observation.get("outcome") != "failed" and check in ("expect_enabled", "expect_disabled"):
        enabled = check == "expect_enabled"
        if expected.get("enabled") is not enabled or observation.get("actual") != expected:
            errors = ("missing matching enabled state",)
    return errors


def _control_failures(
    specs: list[AssertionSpec],
    rules: dict[str, dict[str, Any]],
    declared: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    steps: dict[str, dict[str, Any]],
    events: list[dict[str, Any]],
    timeline: StepTimeline | None,
) -> Iterator[str]:
    # Process in observation order, not declaration order. Passing a missing
    # or substituted prerequisite must not unlock a later failed result.
    required = {a.id: a for a in specs if a.oracle == "ui"}
    passed: dict[str, dict[str, Any]] = {}
    index = None
    for aid, observation in seen.items():
        spec = required.get(aid)
        item = declared.get(aid, {})
        if (
            spec is None
            or item.get("required", True) is not True
            or item.get("claim_id") != spec.claim_id
            or item.get("oracle") != "ui"
            or observation.get("claim_id") != spec.claim_id
            or observation.get("oracle_kind") != "ui"
            or observation.get("outcome") not in ("passed", "failed")
            or not _failure_matches(spec, observation, steps, rules)
        ):
            continue
        step = steps[aid]
        rule = rules.get(aid, {})
        if rule and _expectation_errors(rule, spec, item, observation):
            continue
        if rule.get("actions") or "context_from" in rule:
            if index is None:
                assert timeline is not None
                index = _action_index(events, timeline, single_attempt=True)
            # Unlike diagnostic review, a missing earlier state or context
            # must reject credit even if the result itself failed.
            if _action_error(rule, step, passed, seen, index, events):
                continue
        if observation["outcome"] == "passed":
            passed[aid] = step
        else:
            yield aid
