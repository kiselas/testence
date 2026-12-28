"""Audit ordered operations even when an application's final message is wrong."""

import json
from pathlib import Path

from matrix import ensure, partition, violations

from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun
from testence.ui_policy import _action_index, ui_plan_errors

CASE = "training-admin.ru.core-342"
EXPECTED = [
    ("click", ["form"]),
    ("click", ["app.result"]),
    ("select", ["max.available", "profile", "telegram.available"]),
    ("click", ["telegram.result"]),
]


def audit(path):
    source = read_serial_ledger(path)
    plan = load_plan(Path("specs/academy-notifications.md"))
    base = ui_plan_errors(LoadedRun.from_events(source), plan)
    ensure(
        any(f"{CASE}.telegram.result: missing approved ui proof" in x for x in base),
        "expected failed delivery",
    )
    (group,) = partition(path, Path("specs"))
    start, events, rules, steps, seen = group
    ensure(start["case_id"] == CASE and len(steps) == 26, "wrong case")
    spans, actions = _action_index(events)
    ordered = sorted(pair for bucket in actions.values() for pair in bucket)
    ensure(not violations(rules, steps, seen, events, spans, actions), "original order rejected")
    report = []
    added = 0
    for (a, b), (method, keys) in zip(ordered, EXPECTED, strict=True):
        ensure(events[a]["operation"]["method"] == method, "changed action order")
        if method == "select":
            ensure(events[a]["operation"].get("by") == "label", "selection changed")
        errors = {f"{CASE}.{field}" for field in keys}
        trials = 0
        for delta, edges in (
            ({"dispatch": "not_called"}, (b,)),
            ({"browser_context": "different"}, (a, b)),
            ({"producer": "synthetic"}, (a, b)),
        ):
            changed = events.copy()
            for edge in edges:
                row = events[edge]
                changed[edge] = {**row, "operation": {**row["operation"], **delta}}
            broken = violations(rules, ui_steps(changed), seen, changed, *_action_index(changed))
            ensure(broken == errors, "unexpected policy impact")
            by_seq = {changed[i]["seq"]: changed[i] for i in edges}
            synthetic = [by_seq.get(e.get("seq"), e) for e in source]
            messages = ui_plan_errors(LoadedRun.from_events(synthetic), plan)
            extra = set(messages) - set(base)
            ensure(set(base) <= set(messages), "lost an existing failure")
            if all(seen[aid]["outcome"] == "passed" for aid in errors):
                ensure(
                    len(extra) == len(errors)
                    and all(
                        any(f"{aid}: missing ordered UI action" in text for text in extra)
                        for aid in errors
                    ),
                    "unexpected public diagnostics",
                )
                added += 1
            else:
                ensure(
                    keys == ["telegram.result"] and messages == base,
                    "check public diagnostics on red results",
                )
            trials += 1
        report.append(
            {"seq": events[a]["seq"], "method": method, "affected": keys, "trials": trials}
        )
    return {"run": path.name, "public_delta": added, "operations": report}


if __name__ == "__main__":
    for number in (512, 513, 514):
        print(json.dumps(audit(Path(f"runs/nd058-{number}"))))
