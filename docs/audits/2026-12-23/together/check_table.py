"""Audit isolated CORE-340 reads and mutate copies of evidence, never the source."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors

CASE = "table-service.ru.core-340"
CALL = "css='.service-action:nth-child(2)'"
GROUPS = ("first", "repeat", "restored")


def ids(group):
    return {f"{CASE}.{group}.{name}" for name in ("label", "status")}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def audit(directory, plan, redirect):
    original = load_run(directory)
    source = LoadedRun.from_events(original)
    check(not source.integrity_errors and len(source.tests) == 1, "expected one intact test")
    check(source.tests[0].case_id == CASE, "unexpected case")
    prior = ui_plan_errors(source, plan)
    if redirect:
        check(
            len(prior) == 1
            and prior[0].endswith(f" / {CASE}.owner.reload: missing approved custom proof"),
            "expected exactly the previously reported settings redirect",
        )
        observed = [
            e["actual"]
            for e in original
            if e["kind"] == "assertion" and e.get("outcome") == "failed"
        ]
        check(
            observed
            == [{"route": False, "no_redirect": False, "settings": False, "selected": True}],
            "redirect evidence differs",
        )
    else:
        check(not prior, "expected an approved baseline")
    steps = ui_steps(original)
    grouped = {k for k in steps if steps[k]["operation"]["method"] == "expect_together"}
    check(grouped == set().union(*(ids(g) for g in GROUPS)), "unexpected group membership")
    owners = {}
    for group in GROUPS:
        left, right = (steps[k] for k in sorted(ids(group)))
        op = left["operation"]
        check(left is right and op["together"] == group, "missing common sample")
        owners[group] = op["browser_context"]
    check(
        owners["first"] == owners["restored"] != owners["repeat"], "expected two different guests"
    )
    check(
        len({step["operation"]["browser_context"] for step in steps.values()}) == 3,
        "expected two guests and owner",
    )

    def damage(mode, group):
        run = LoadedRun.from_events(deepcopy(original))
        events = run.events
        if mode == "wrong_user":
            clicks = [
                e
                for e in events
                if e["kind"] == "step.start"
                and e.get("target") == CALL
                and e.get("operation", {}).get("method") == "click"
                and e["operation"]["browser_context"] == owners[group]
            ]
            check(len(clicks) == 1, "expected one submission in this context")
            edges = [
                e
                for e in events
                if e["kind"] in {"step.start", "step.end"} and e.get("step") == clicks[0]["step"]
            ]
            check(len(edges) == 2, "ambiguous click edges")
            for edge in edges:
                edge["operation"]["browser_context"] = owners[
                    "repeat" if group == "first" else "first"
                ]
        else:
            status = next(
                e
                for e in events
                if e["kind"] == "assertion" and e.get("assertion_id") == f"{CASE}.{group}.status"
            )
            if mode == "dropped":
                events.remove(status)
            elif mode == "wrong_attempt":
                status["attempt_id"] = "another"
            elif mode == "false_observation":
                status["actual"]["matched"] = False
            else:
                raise ValueError("unexpected mutation")
            remaining = ui_steps(events)
            check(
                grouped.intersection(remaining) == grouped - ids(group),
                "damage must invalidate exactly one pair",
            )
        errors = ui_plan_errors(run, plan)
        check(set(prior).issubset(errors), "baseline issue disappeared")
        check(
            all(any(f" / {aid}: " in error for error in errors) for aid in ids(group)),
            "accepted inconsistent row",
        )

    mutations = 0
    for group in GROUPS:
        for mode in ("dropped", "wrong_attempt", "false_observation", "wrong_user"):
            if mode == "wrong_user" and group == "restored":
                continue
            damage(mode, group)
            mutations += 1
    check(ui_plan_errors(source, plan) == prior, "source changed")
    return {
        "baseline_errors": len(prior),
        "ui": len(steps),
        "paired": len(grouped),
        "groups": len(owners),
        "rejected": mutations,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("run")
    parser.add_argument(
        "--expected-redirect",
        action="store_true",
        help="Require the known red baseline and retain exit 1",
    )
    args = parser.parse_args()
    report = audit(
        args.suite / "runs" / args.run,
        load_plan(args.suite / "specs/table-guest.md"),
        args.expected_redirect,
    )
    print(json.dumps(report))
    raise SystemExit(int(bool(report["baseline_errors"])))
