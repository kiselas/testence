"""Shadow review of action ownership on three sanitized, serial NextDish runs.

No writer, no target traffic and no change to the approved plan. Each mutation
uses new in-memory event dictionaries. Never count this as an assurance verdict.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import _action_error, _action_index, ui_plan_errors, ui_rules

TRIALS = {
    440: ("table-queue", "table-service.ru.core-341", "reload"),
    441: ("table-queue", "table-service.ru.core-341", "reload"),
    442: ("loyalty-limits", "loyalty.ru.core-322", "operator.expired"),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def inputs(suite, number):
    name, case, defect = TRIALS[number]
    plan = load_plan(suite / "specs" / f"{name}.md")
    path = suite / "runs" / f"nd058-{number}"
    events = load_run(path)
    require(events and all(e.get("run_id") == path.name for e in events), "mixed run")
    run = LoadedRun.from_events(events)
    require(not run.integrity_errors and len(run.tests) == 1, "expected one intact test")
    test = run.tests[0]
    require(test.case_id == case, "unexpected case")
    errors = ui_plan_errors(run, plan)
    require(len(errors) == 1 and f" / {case}.{defect}: " in errors[0], "unexpected baseline")
    return plan, [e for e in run.events if e.get("proof_id") == test.proof_id], events, errors


def devices(events):
    contexts = {
        event["operation"].get("browser_context")
        for event in events
        if event["kind"] == "step.start" and "operation" in event
    }
    require(all(isinstance(ctx, str) and ctx for ctx in contexts), "unidentified device")
    return sorted(contexts)


def analyze(plan, events):
    checks = ui_steps(events)
    rules = ui_rules(plan)
    require(checks.keys() == rules.keys(), "incomplete UI binding")
    seen = {e["assertion_id"]: e for e in events if e["kind"] == "assertion"}
    spans, actions = _action_index(events)
    contexts = devices(events)
    by_context = {
        context: {
            key: [
                edge for edge in edges if events[edge[0]]["operation"]["browser_context"] == context
            ]
            for key, edges in actions.items()
        }
        for context in contexts
    }
    categories = {}
    for key, rule in rules.items():
        step = checks[key]
        require(
            seen[key]["outcome"] == "passed" and rule.get("actions"), "need actions and passed UI"
        )
        require(
            not _action_error(rule, step, checks, seen, spans, actions, events), "broken action"
        )
        possible = {
            ctx
            for ctx, subset in by_context.items()
            if not _action_error(rule, step, checks, seen, spans, subset, events)
        }
        current = step["operation"]["browser_context"]
        if not possible:
            label = "mixed"
        elif current not in possible:
            label = "cross"
        elif len(possible) > 1:
            label = "multiple"
        else:
            label = "same"
        categories[key] = label
    return categories, actions


def exchange(events, step_id, other):
    moved = 0
    result = []
    for event in events:
        if event["kind"] in {"step.start", "step.end"} and event.get("step") == step_id:
            op = event["operation"]
            require(op["browser_context"] != other, "same context")
            event = event | {"operation": op | {"browser_context": other}}
            moved += 1
        result.append(event)
    require(moved == 2, "missing edge")
    return result


def handoff_errors(plan, events, *, after_cancel=True):
    """Check only the second offer. References come from the case, never raw IDs."""
    base = "loyalty.ru.core-322."
    steps = ui_steps(events)
    rules = ui_rules(plan)
    seen = {e["assertion_id"]: e for e in events if e["kind"] == "assertion"}
    spans, actions = _action_index(events)
    operator = steps[base + "before"]["operation"]["browser_context"]
    guest = steps[base + "card"]["operation"]["browser_context"]
    require(guest != operator, "roles collapsed")
    require(steps[base + "cancelled"]["operation"]["browser_context"] == operator, "wrong cancel")
    failures = set()
    for name in ("urgent", "proposal", "rejected", "guest.balance", "resolved", "after"):
        key = base + name
        rule = rules[key]
        step = steps[key]
        reader = operator if name in {"resolved", "after"} else guest
        expected = [operator, guest, guest]
        if name not in {"urgent", "proposal"}:
            expected.append(guest)
        # Unique action keys only. Repeated targets within one rule need a positional matcher.
        owners = {
            (a["method"], a["target"]): ctx
            for a, ctx in zip(rule["actions"], expected, strict=True)
        }
        require(len(owners) == len(expected), "repeated action in rule")
        require(
            not any(k in rule for k in ("actions_after", "transition_from", "together")),
            "new scope",
        )
        if after_cancel:
            rule = rule | {"actions_after": base + "cancelled"}
        allowed = {
            k: [
                edge
                for edge in edges
                if events[edge[0]]["operation"]["browser_context"] == owners[k[-2:]]
            ]
            for k, edges in actions.items()
            if k[-2:] in owners
        }
        if step["operation"]["browser_context"] != reader or _action_error(
            rule, step, steps, seen, spans, allowed, events
        ):
            failures.add(name)
    return failures


def probe_handoff(plan, events, ledger, baseline, contexts):
    require(not handoff_errors(plan, events), "rejected real handoff")
    results = Counter()
    for step in ("s61", "s72", "s79", "s81", "s89"):
        start = next(e for e in events if e["kind"] == "step.start" and e["step"] == step)
        for other in contexts:
            if other == start["operation"]["browser_context"]:
                continue
            moved = exchange(events, step, other)
            errors = handoff_errors(plan, moved)
            if step == "s61":
                require(not errors, "first send counted as second")
                results["outside_window"] += 1
                continue
            changed_run = LoadedRun.from_events(exchange(ledger, step, other))
            require(not changed_run.integrity_errors, "handoff mutant integrity")
            require(ui_plan_errors(changed_run, plan) == baseline, "policy detected handoff swap")
            expected = {"rejected", "guest.balance", "resolved", "after"}
            if step != "s89":
                expected.update({"urgent", "proposal"})
            require(errors == expected, "unexpected affected checks")
            results["scoped_rejected"] += 1
            if not handoff_errors(plan, moved, after_cancel=False):
                require(step == "s72", "unexpected shadowed action")
                results["miss_without_boundary"] += 1
    require(
        results == {"outside_window": 3, "scoped_rejected": 12, "miss_without_boundary": 3},
        "changed handoff",
    )
    return dict(results)


def probe(suite, number):
    plan, events, ledger, baseline = inputs(suite, number)
    categories, actions = analyze(plan, events)
    contexts = devices(events)
    queue = number in (440, 441)
    require(len(contexts) == (3 if queue else 4), "missing participant")
    controls = []
    pending = f"{TRIALS[number][1]}.guest.pending"
    if queue:
        rule = ui_rules(plan)[pending]
        checks = ui_steps(events)
        anchor = checks[rule["actions_after"]]
        guest = checks[pending]["operation"]["browser_context"]
        require(anchor["operation"]["browser_context"] == guest, "wrong guest anchor")
        require(categories[pending] == "same", "guest baseline")
        require(
            rule["actions"]
            == [{"method": "click", "target": "css='.service-action:nth-child(2)'"}],
            "changed click",
        )
    affected = Counter()
    changed = set()
    for edges in actions.values():
        for start, _ in edges:
            event = events[start]
            previous = event["operation"]["browser_context"]
            for other in contexts:
                if previous == other:
                    continue
                moved = exchange(events, event["step"], other)
                try:
                    after, _ = analyze(plan, moved)
                except ValueError as exc:
                    if str(exc) != "broken action":
                        raise
                    affected["rejected"] += 1
                    continue
                lost = {
                    k
                    for k, v in categories.items()
                    if v in {"same", "multiple"} and after[k] in {"cross", "mixed"}
                }
                if queue and pending in lost:
                    require(previous == guest, "expected guest click")
                    changed_run = LoadedRun.from_events(exchange(ledger, event["step"], other))
                    require(not changed_run.integrity_errors, "mutant integrity")
                    require(ui_plan_errors(changed_run, plan) == baseline, "policy detected swap")
                    controls.append(event["step"])
                if lost:
                    affected["lost_same_context_candidate"] += 1
                    changed.update(lost)
                else:
                    affected["other"] += 1
    if queue:
        require(len(controls) == 2 and len(set(controls)) == 1, "expected two swaps of one click")
    return {
        "handoff": {} if queue else probe_handoff(plan, events, ledger, baseline, contexts),
        "guest_click_controls": controls,
        "run": number,
        "contexts": len(contexts),
        "rules": dict(Counter(categories.values())),
        "cross_or_mixed": sorted(k for k, v in categories.items() if v in {"cross", "mixed"}),
        "mutations": dict(affected),
        "affected": sorted(changed),
    }


if __name__ == "__main__":
    for n in TRIALS:
        print(json.dumps(probe(Path(sys.argv[1]), n)))
