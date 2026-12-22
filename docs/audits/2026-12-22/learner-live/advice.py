"""CORE-289. Repeated UI actions must each have their own proof, even across a role change."""

import sys
from pathlib import Path
from time import perf_counter

from batch import collect
from rehearsal import actions, check
from stand.probe_first import check_bindings
from stand.review_ui import attempts

from testence.contracts import load_plan
from testence.metrics import load_run
from testence.ui_policy import ui_rules


def review(run):
    plan = load_plan(Path("specs/learner-advice.md"))
    collect([run])
    (events,) = attempts(load_run(Path(f"runs/nd058-{run}"))).values()
    check(events[0]["plan_digest"] == plan.digest, "different plan")
    check(check_bindings(plan, events) == 16 and not actions(plan, events), "invalid baseline")
    targets = {(a["method"], a["target"]) for r in ui_rules(plan).values() for a in r["actions"]}
    steps = [
        e
        for e in events
        if e["kind"] == "step.start"
        and ((e.get("operation") or {}).get("method"), e.get("target")) in targets
    ]
    groups = ["term prior answer source excerpt"] * 2 + [
        "asked refusal",
        "first.selected restored preserved",
        "second.selected",
        "logout",
        "summary tasks refusals incorrect",
        "summary tasks refusals incorrect",
    ]
    check(len(steps) == len(groups), "unexpected number of actions")
    started = perf_counter()
    count = 0
    for step, group in zip(steps, groups, strict=True):
        expected = {"training-learner.ru.core-289." + k for k in group.split()}
        for altered in (
            [e for e in events if e.get("step") != step["step"]],
            [dict(e, operation={"method": "verify"}) if e is step else e for e in events],
        ):
            failures = actions(plan, altered)
            check(failures == expected, f"{step['step']} wrong scope: {sorted(failures)}")
            count += 1
    for event in events:
        if event["kind"] != "assertion" or event["oracle_kind"] != "ui":
            continue
        for change in ({"oracle_kind": "api"}, {"outcome": "failed"}):
            try:
                check_bindings(plan, [dict(e, **change) if e is event else e for e in events])
            except AssertionError:
                count += 1
            else:
                raise ValueError(f"unnoticed mutation {event['assertion_id']}")
    check(count == 48, "missing mutation")
    print(run, count, "rejected", round((perf_counter() - started) * 1000, 2), "ms")  # noqa: T201


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Pass at least one original synthetic ND-058 run number")
    for number in sys.argv[1:]:
        review(int(number))
