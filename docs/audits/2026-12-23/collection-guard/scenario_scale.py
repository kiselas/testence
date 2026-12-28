"""Paired parsing and negative UI review for a many-scenario plan."""

import subprocess
import sys
from copy import deepcopy
from dataclasses import asdict, replace
from statistics import median
from time import perf_counter_ns
from types import ModuleType

from attempt_batch import BASE, previous

from testence import ui_policy
from testence.contracts import PlanSpec
from testence.export import LoadedRun


def prior_plan():
    source = subprocess.check_output(["git", "show", BASE + ":src/testence/contracts/plan.py"])
    module = ModuleType("testence.contracts._prior_plan")
    sys.modules[module.__name__] = module
    exec(compile(source, BASE, "exec"), module.__dict__)
    return module.PlanSpec


def document(n):
    cases = []
    claims = [dict(id="ready", statement="Form initially ready", oracles=["ui"])]
    assertions = [dict(id="open", claim_id="ready", oracle="ui", expected="Pending")]
    rules = {"open": dict(check="expect_text", target="testid='status'")}
    for i in range(n):
        cid = f"saved.{i}"
        aid = f"done.{i}"
        cases.append(dict(id=f"case.{i}", title=f"Save {i}", claims=[cid, "ready"]))
        claims.append(dict(id=cid, statement=f"Saved {i}", oracles=["ui", "api"]))
        assertions.extend(
            [
                dict(id=aid, claim_id=cid, oracle="ui", expected=f"Saved {i}"),
                dict(id=f"db.{i}", claim_id=cid, oracle="api"),
            ]
        )
        rules[aid] = dict(
            check="expect_text",
            target="testid='status'",
            actions_after="open",
            actions=[dict(method="click", target="role='button' name='Save'")],
        )
    return {
        "schema": "testence/planspec/2",
        "project_id": "shop",
        "id": "checkout",
        "title": "Orders",
        "scenarios": cases,
        "claims": claims,
        "assertions": assertions,
        "x-testence-ui": rules,
    }


def measure(n, description, functions, validate):
    times = [[], []]
    for i in range(-1, 12):
        for arm in (i % 2, 1 - i % 2):
            start = perf_counter_ns()
            result = functions[arm]()
            duration = perf_counter_ns() - start
            validate(result)
            del result
            if i >= 0:
                times[arm].append(duration / 1e6)
    a, b = times
    print(
        n,
        description,
        "ms",
        round(median(a), 3),
        round(median(b), 3),
        "paired %",
        round(median(100 * (1 - y / x) for x, y in zip(a, b, strict=True)), 2),
        "wins",
        sum(x > y for x, y in zip(a, b, strict=True)),
    )


def check(before, old_cls, n):
    doc = document(n)
    original = deepcopy(doc)
    plan = PlanSpec.from_dict(doc)
    spec = asdict(plan)

    def verify_plan(result):
        assert asdict(result) == spec and doc == original

    measure(
        n, "parse", (lambda: old_cls.from_dict(doc), lambda: PlanSpec.from_dict(doc)), verify_plan
    )
    expected = [f"case.{i}: missing approved UI scenario" for i in range(n)]
    run = LoadedRun(project_id="shop")

    def verify_errors(errors):
        assert errors == expected

    measure(
        n,
        "missing",
        (lambda: before.ui_plan_errors(run, plan), lambda: ui_policy.ui_plan_errors(run, plan)),
        verify_errors,
    )
    assert before.ui_rules(plan) == ui_policy.ui_rules(plan)
    for scenario, specs in ui_policy._scenario_specs(plan):
        assert specs == [a for a in plan.assertions if a.required and a.claim_id in scenario.claims]

    for field in ("actions_after", "context_from", "transition_from"):
        broken = deepcopy(plan)
        key = f"done.{n - 1}"
        rule = broken.extensions["x-testence-ui"][key]
        rule[field] = rule.pop("actions_after")
        last = broken.scenarios[-1]
        broken = replace(
            broken, scenarios=(*broken.scenarios[:-1], replace(last, claims=last.claims[:-1]))
        )
        errors = []
        for module in (before, ui_policy):
            try:
                module.ui_rules(broken)
            except ValueError as exc:
                errors.append(str(exc))
        assert len(errors) == 2 and errors[0] == errors[1] and f"{key}.{field}" in errors[0]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    before = previous()
    old_cls = prior_plan()
    for size in (1, 100, 1000):
        check(before, old_cls, size)
