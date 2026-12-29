"""Isolate the cost of validating a UI rule, keeping worker ownership checks fixed."""

import json
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import ModuleType

from review_actions import measure as batch
from scenario_scale import document

from testence import ui_policy
from testence.contracts import PlanSpec, load_plan
from testence.export import LoadedRun


def module():
    code = subprocess.check_output(["git", "show", "800d59c:src/testence/ui_policy.py"])
    m = ModuleType("testence._prior_policy")
    exec(compile(code, "800d59c", "exec"), m.__dict__)
    return m


def outcome(function, plan):
    try:
        return ("ok", function(plan))
    except ValueError as exc:
        return ("error", type(exc).__name__, str(exc))


def mutations(before, after, base):
    variants = []
    rules = base.extensions["x-testence-ui"]
    for field in ("actions_after", "transition_from", "context_from"):
        for member in ("open", "missing", "done.1", None):
            changed = deepcopy(base)
            row = changed.extensions["x-testence-ui"]["done.1"]
            del row["actions_after"]
            row[field] = member
            variants.append(changed)
    for key in ("actions", "target", "check", "together", "unique", "unknown"):
        for value in (None, False, [], {}, ["wrong"], ""):
            variant = deepcopy(base)
            variant.extensions["x-testence-ui"]["done.1"][key] = value
            variants.append(variant)
    variants += [
        replace(base, extensions={"x-testence-ui": x}) for x in (None, [], {}, dict(rules))
    ]
    errors = 0
    for plan in variants:
        old = outcome(before, plan)
        assert outcome(after, plan) == old
        errors += old[0] == "error"
    print("mutations", len(variants), "rejected", errors)
    assert errors > 40


def measure(name, readers, count):
    expected = readers[0]()
    samples = []
    for i in range(-1, 32):
        pair = [0, 0]
        for j in (i % 2, 1 - i % 2):
            read = readers[j]
            start = perf_counter_ns()
            for _ in range(count):
                assert read() == expected
            pair[j] = (perf_counter_ns() - start) / count / 1000
        if i >= 0:
            samples.append(pair)
    a, b = zip(*samples, strict=True)
    print(
        name,
        "us",
        round(median(a), 3),
        round(median(b), 3),
        "paired %",
        round(median(100 * (1 - y / x) for x, y in samples), 2),
        "wins",
        sum(x > y for x, y in samples),
    )
    return samples


def run(root, output, suite=None):
    assert not output.exists()
    before, after = module(), module()
    # Hold the surrounding policy code constant, including the S8-330 guard.
    after.ui_rules = ui_policy.ui_rules
    if suite is not None:
        after = ui_policy
    plain = load_plan(root / "approved.json")
    many = PlanSpec.from_dict(document(100))
    mutations(before.ui_rules, after.ui_rules, PlanSpec.from_dict(document(3)))
    results = {}
    for name, plan, count in (
        ("plain", plain, 800),
        ("empty", replace(plain, extensions=None), 800),
        ("scoped", many, 8),
    ):
        results[name] = measure(
            name, (lambda: before.ui_rules(plan), lambda: after.ui_rules(plan)), count
        )
    for label, run_id in (
        ("normal", "r-20261226-131455-62f886"),
        ("substitute", "r-20261226-131505-d40ffb"),
    ):
        report = LoadedRun.from_directory(root / "runs" / run_id)
        assert bool(before.ui_plan_errors(report, plain)) == (label == "substitute")
        results[label] = measure(
            label,
            (
                lambda: before.ui_plan_errors(report, plain),
                lambda: after.ui_plan_errors(report, plain),
            ),
            200,
        )
    if suite is not None:
        report = LoadedRun.from_directory(suite / "runs" / "s8295-cho-pairedcss")
        plans = []
        assert len(report.tests) == 24
        for test in report.tests:
            name = test.plan_id.split(".")[1]
            assert name.startswith("banquet-") and name.replace("-", "").isalpha()
            plan = load_plan(suite / "specs" / f"{name}.md")
            assert plan.id == test.plan_id
            plans.append(plan)
        batch(report, plans, before, 80)
    with output.open("x", encoding="utf-8") as file:
        json.dump(results, file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(*(Path(argument) for argument in sys.argv[1:]))
