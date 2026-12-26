"""Audit approved UI review against lost write ownership, without editing a run."""

import subprocess
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from types import ModuleType

from review_actions import measure

from testence import ui_policy
from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run

BASE = "39f97a2"


def previous():
    source = subprocess.check_output(["git", "show", BASE + ":src/testence/ui_policy.py"])
    module = ModuleType("testence._prior_policy")
    exec(compile(source, BASE, "exec"), module.__dict__)
    return module


def check(suite):
    before = previous()
    directory = suite / "runs" / "s8295-cho-pairedcss"
    ledger = directory / "run.jsonl"
    digest = sha256(ledger.read_bytes()).hexdigest()
    run = LoadedRun.from_events(load_run(directory))
    assert len(run.tests) == 24
    plans = []
    for test in run.tests:
        name = test.plan_id.split(".")[1]
        assert name.startswith("banquet-") and name.replace("-", "").isalpha()
        plan = load_plan(suite / "specs" / f"{name}.md")
        assert plan.id == test.plan_id
        plans.append(plan)
    measure(run, plans, before, 80)
    expected = before.ui_plan_errors_batch(run, plans)
    counts = Counter()
    for i, (test, plan) in enumerate(zip(run.tests, plans, strict=True)):
        events = [e for e in run.events if e.get("proof_id") == test.proof_id]
        (setup,) = [e for e in events if e["kind"] == "api.request"]
        assert setup["method"] == "POST"
        rules = ui_policy.ui_rules(plan)
        observed = {e["assertion_id"]: e["outcome"] for e in events if e["kind"] == "assertion"}
        steps = ui_steps(events)
        aid = next(a for a, r in rules.items() if r.get("actions") and observed[a] == "passed")
        edge = steps[aid]
        pos = next(j for j, e in enumerate(run.events) if e is edge)
        neighbor = run.tests[(i + 1) % len(run.tests)].proof_id
        assert test.proof_id != neighbor
        for binding, owner in (("absent", None), ("other", neighbor)):
            for method in ("GET", "POST"):
                fake = dict(setup, method=method, event_id="private:99999", url="/synthetic")
                if owner is None:
                    del fake["proof_id"]
                else:
                    fake["proof_id"] = owner
                run.events.insert(pos, fake)
                try:
                    old = before.ui_plan_errors_batch(run, plans)
                    actual = ui_policy.ui_plan_errors_batch(run, plans)
                    assert old == expected
                    for j, (prior, current) in enumerate(zip(expected, actual, strict=True)):
                        if method == "POST" and i == j:
                            extra = [m for m in current if m not in prior]
                            assert len(extra) == 1 and "active UI attempt" in extra[0]
                            assert [m for m in current if m not in extra] == prior
                        else:
                            assert prior == current
                    counts[method, binding] += 1
                finally:
                    assert run.events.pop(pos) is fake
    print(dict(counts))
    assert len(counts) == 4 and set(counts.values()) == {24}
    assert ui_policy.ui_plan_errors_batch(run, plans) == expected
    assert sha256(ledger.read_bytes()).hexdigest() == digest
    print(digest)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    check(Path(sys.argv[1]))
