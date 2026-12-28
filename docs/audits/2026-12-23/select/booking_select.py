"""Audit dispatch evidence on unchanged serial booking runs and synthetic copies."""

import argparse
import json
from pathlib import Path

from matrix import ensure, matrix, partition

from testence.assurance import ui_steps
from testence.ui_policy import _action_index

CASE = "booking.ru.core-359"
STAGES = ("first", "repeat", "limit")
SCOPES = (
    "project_id",
    "run_id",
    "case_id",
    "variant_id",
    "attempt",
    "plan_digest",
    "test_digest",
    "policy_digest",
)


def observations(group):
    start, events, *_ = group
    declared = {a["id"]: a for a in start["assertions"]}
    actual = [e for e in events if e["kind"] == "assertion"]
    outcomes = {e["assertion_id"]: e["outcome"] for e in actual}
    ensure(
        start["case_id"] == CASE
        and len(actual) == len(declared) == len(start["assertions"])
        and declared.keys() == outcomes.keys()
        and all(a["required"] for a in declared.values()),
        "incomplete booking proof",
    )
    return {k: (a, outcomes[k]) for k, a in declared.items()}


def refusals(group):
    result, errors, _ = matrix(group, fast=True)
    ensure(not errors, "original order rejected")
    ensure(result == matrix(group, fast=False)[0], "indexed and reference refusals differ")
    return result


def compare(before, current):
    prior, now = observations(before), observations(current)
    extra = {f"{CASE}.{stage}.time" for stage in STAGES}
    ensure(now.keys() - prior.keys() == extra, "different new checks")
    ensure(all(now[k] == v for k, v in prior.items()), "changed old check or outcome")
    ensure(all(now[k][1] == "passed" for k in extra), "time not confirmed")
    original, changes = refusals(before), refusals(current)
    start, events, rules, steps, seen = current
    old = before[1]
    selects = sorted(i for i in changes if events[i]["operation"]["method"] == "select")
    remaining = sorted(changes.keys() - set(selects))
    for i, j in zip(sorted(original), remaining, strict=True):
        ensure(
            old[i]["target"] == events[j]["target"]
            and old[i]["operation"]["method"] == events[j]["operation"]["method"]
            and original[i] == changes[j],
            "changed action sequence or coverage",
        )
    spans, _ = _action_index(events)
    trials = 0
    for stage, i in zip(STAGES, selects, strict=True):
        expected = f"{CASE}.{stage}.time"
        ensure(changes[i] == [expected], "wrong missing selection attribution")
        a, b = spans[id(events[i])]
        ensure(events[a]["operation"]["by"] == "label", "wrong selection mode")
        for field in SCOPES:
            for positions in ((a,), (b,), (a, b)):
                changed = events.copy()
                for pos in positions:
                    changed[pos] = {**events[pos], field: "another"}
                trial = start, changed, rules, ui_steps(changed), seen
                initial = matrix(trial, fast=True)[1]
                ensure(initial == [expected], "wrong variant or source accepted")
                trials += 1
        for delta in (
            {"by": "value"},
            {"browser_context": "another"},
            {"producer": "testence.dsl.steps.Actions.fill"},
        ):
            changed = events.copy()
            for pos in (a, b):
                row = events[pos]
                changed[pos] = {**row, "operation": {**row["operation"], **delta}}
            trial = start, changed, rules, ui_steps(changed), seen
            ensure(matrix(trial, fast=True)[1] == [expected], "wrong dispatch accepted")
            trials += 1
    return {
        "run": start["run_id"],
        "retained": len(prior),
        "ui": len(steps),
        "before": [sum(map(bool, original.values())), len(original)],
        "now": [sum(map(bool, changes.values())), len(changes)],
        "selections": [events[i]["seq"] for i in selects],
        "rejected_mutations": trials,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_specs", type=Path)
    parser.add_argument("--specs", type=Path, default=Path("specs"))
    args = parser.parse_args()
    for previous, latest in ((489, 500), (490, 501), (491, 502)):
        (old,) = partition(Path(f"runs/nd058-{previous}"), args.baseline_specs)
        (new,) = partition(Path(f"runs/nd058-{latest}"), args.specs)
        print(json.dumps(compare(old, new)))


if __name__ == "__main__":
    main()
