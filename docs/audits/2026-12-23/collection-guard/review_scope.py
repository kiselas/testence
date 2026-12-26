"""Check reviewed UI boundaries against in-memory mutations of the 24-case ledger."""

import argparse
from collections import Counter
from copy import copy
from hashlib import sha256
from pathlib import Path

from attempt_projection import prior, validate_banquets
from review_actions import measure

from testence import ui_policy
from testence.contracts import load_plan
from testence.export import LoadedRun

BASE = "9b933bb"


def mutate(run, plan, test, before, counts):
    rows = copy(run)
    rows.tests = [test]
    events = rows.events = [e for e in run.events if e.get("proof_id") == test.proof_id]
    (request,) = [e for e in events if e["kind"] == "api.request"]
    assert request["method"] == "POST"
    clean = before.ui_plan_errors(rows, plan)
    assert ui_policy.ui_plan_errors(rows, plan) == clean
    for i, observation in enumerate(events):
        if observation["kind"] != "assertion" or observation.get("oracle_kind") != "ui":
            continue
        aid = observation["assertion_id"]
        counts[observation["outcome"]] += 1
        for field, value, reason in (
            ("parameters", {"probe": "a" * 64}, "evidence belongs to a different attempt"),
            ("step", "probe", f" / {aid}: no bound UI check"),
        ):
            events[i] = dict(observation, **{field: value})
            try:
                result = ui_policy.ui_plan_errors(rows, plan)
                assert result == before.ui_plan_errors(rows, plan)
                # Failed observations already report a missing approved proof.
                if field != "step" or observation["outcome"] == "passed":
                    assert not any(reason in m for m in clean)
                    assert any(reason in m for m in result)
                    counts[field] += 1
            finally:
                events[i] = observation
        for method in ("GET", "POST"):
            probe = dict(request, event_id="probe:1", method=method, url="/synthetic")
            events.insert(i + 1, probe)
            try:
                result = ui_policy.ui_plan_errors(rows, plan)
                assert result == before.ui_plan_errors(rows, plan)
                if method == "POST":
                    reason = f" / {aid}: unexpected test API request during UI check"
                    assert not any(reason in m for m in clean)
                    assert any(reason in m for m in result)
                else:
                    assert result == clean
                counts[method] += 1
            finally:
                assert events.pop(i + 1) is probe
    assert ui_policy.ui_plan_errors(rows, plan) == clean


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    suite = parser.parse_args().suite
    directory = suite / "runs" / "s8295-chad-pairedcss"
    ledger = directory / "run.jsonl"
    digest = sha256(ledger.read_bytes()).hexdigest()
    before = prior("ui_policy", BASE)
    old = prior("assurance", BASE)
    before.index_attempt = old.index_attempt
    before.ui_steps = old.ui_steps
    before.attempt_scope = old.attempt_scope
    run = LoadedRun.from_directory(directory)
    validate_banquets(run)
    plans = []
    for test in run.tests:
        name = test.plan_id.split(".")[1]
        assert name.startswith("banquet-") and name.replace("-", "").isalpha()
        plan = load_plan(suite / "specs" / f"{name}.md")
        assert plan.id == test.plan_id
        plans.append(plan)
    measure(run, plans, before, 48)
    counts = Counter()
    for test, plan in zip(run.tests, plans, strict=True):
        mutate(run, plan, test, before, counts)
    print(dict(counts))
    assert counts == dict(passed=645, failed=10, parameters=655, step=645, GET=655, POST=655)
    assert sha256(ledger.read_bytes()).hexdigest() == digest
    print(digest)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
