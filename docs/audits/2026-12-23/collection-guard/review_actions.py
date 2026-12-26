"""Exercise protected action windows on local, synthetic NextDish banquet receipts."""

import argparse
import importlib.util
from collections import Counter
from copy import copy
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence import ui_policy
from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run


def baseline(path):
    spec = importlib.util.spec_from_file_location("testence._prior_windows", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inject(run, plans, previous):
    counts = Counter()
    for test, plan in zip(run.tests, plans, strict=True):
        events = [e for e in run.events if e.get("proof_id") == test.proof_id]
        rows = copy(run)
        rows.events = events
        rows.tests = [test]
        steps = ui_steps(events)
        rules = ui_policy.ui_rules(plan)
        counts["ui"] += len(rules)
        assert len(rules) == sum(a.required and a.oracle == "ui" for a in plan.assertions)
        pinned = [key for key, rule in rules.items() if rule.get("actions")]
        counts["pinned"] += len(pinned)
        expected = previous.ui_plan_errors(rows, plan)
        assert ui_policy.ui_plan_errors(rows, plan) == expected
        assert bool(expected) == (test.assurance != "verified")
        observed = {e["assertion_id"]: e["outcome"] for e in events if e["kind"] == "assertion"}
        (template,) = [e for e in events if e["kind"] == "api.request"]
        assert template["method"] == "POST"
        for aid in pinned:
            rule = rules[aid]
            anchor = rule.get("actions_after") or rule.get("transition_from")
            anchored = not anchor or observed[anchor] == "passed"
            if not anchored:
                assert any(f" / {aid}: missing earlier successful UI check" in m for m in expected)
                counts["failed_anchor"] += 1
            index = events.index(steps[aid])
            for method in ("POST", "GET"):
                # The copy has the same attempt as the original setup request.
                fake = dict(template, method=method, event_id="probe:99999", url="/synthetic")
                events.insert(index, fake)
                try:
                    assert previous.ui_plan_errors(rows, plan) == expected
                    errors = ui_policy.ui_plan_errors(rows, plan)
                    if method == "POST" and anchored:
                        assert all(m in errors for m in expected)
                        assert any(
                            f" / {aid}: unexpected test API request during reviewed UI actions"
                            in msg
                            for msg in errors
                        )
                    else:
                        assert errors == expected
                    if anchored:
                        counts[method] += 1
                finally:
                    assert events.pop(index) is fake
    assert counts["POST"] == counts["GET"] == counts["pinned"] - counts["failed_anchor"]
    print(dict(counts))


def measure(run, plans, before, rounds):
    expected = before.ui_plan_errors_batch(run, plans)
    assert ui_policy.ui_plan_errors_batch(run, plans) == expected
    print(len(run.tests), len(run.events), sum(map(bool, expected)), sum(map(len, expected)))
    timings = {"before": [], "after": []}
    pair = (("before", before), ("after", ui_policy))
    for i in range(rounds):
        for label, module in pair if i % 2 == 0 else reversed(pair):
            start = perf_counter_ns()
            result = module.ui_plan_errors_batch(run, plans)
            elapsed = perf_counter_ns() - start
            assert result == expected
            timings[label].append(elapsed / 1e6)
    print("median ms", {k: round(median(v), 3) for k, v in timings.items()})
    print(
        "paired savings", median(100 * (1 - b / a) for a, b in zip(*timings.values(), strict=True))
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("old_module", type=Path)
    parser.add_argument("--rounds", default=48, type=int)
    args = parser.parse_args()
    directory = args.suite / "runs" / "s8295-cho-pairedcss"
    ledger = directory / "run.jsonl"
    digest = sha256(ledger.read_bytes()).hexdigest()
    before = baseline(args.old_module)
    run = LoadedRun.from_events(load_run(directory))
    assert len(run.tests) == 24
    plans = []
    for test in run.tests:
        name = test.plan_id.split(".")[1]
        assert name.startswith("banquet-") and name.replace("-", "").isalpha()
        plan = load_plan(args.suite / "specs" / f"{name}.md")
        assert plan.id == test.plan_id
        plans.append(plan)
    measure(run, plans, before, args.rounds)
    inject(run, plans, before)
    assert sha256(ledger.read_bytes()).hexdigest() == digest
    print(digest)


if __name__ == "__main__":
    main()
