"""Exercise check boundaries on copies of sanitized local regression fixtures."""

import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def review(directory, check, require):
    plan = load_plan(directory / "plan.json")
    path = next(p for p in (directory / "runs").iterdir() if not p.name.endswith("-collection"))
    events = load_run(path)
    run = LoadedRun.from_events(events)
    assert not ui_plan_errors(run, plan)
    end = next(e for e in events if e["kind"] == "test.end")
    times = []
    for _ in range(250):
        before = perf_counter_ns()
        assert evaluate_attempt(events, end)["assurance"] == "verified"
        assert not ui_plan_errors(run, plan)
        times.append((perf_counter_ns() - before) / 1e3)
    print(check, path.name, round(median(times), 2), "us")
    start, stop = [i for i, e in enumerate(events) if e.get("operation", {}).get("method") == check]
    report = Counter()
    for pos in range(start, stop + 2):
        for method in ("GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE", "PATCH", None):
            data = deepcopy(events)
            data.insert(
                pos,
                {**data[start], "kind": "api.request", "method": method, "event_id": "gw0:9999"},
            )
            state = evaluate_attempt(data, end)
            errors = ui_plan_errors(LoadedRun.from_events(data), plan)
            if start < pos <= stop and method not in ("GET", "HEAD", "OPTIONS"):
                report["injected"] += 1
                report["unverified"] += state["assurance"] == "unverified"
                report["detected"] += bool(errors)
                if require:
                    assert state["assurance"] == "unverified"
                    assert state["observed_required_assertions"] == int(check == "expect_enabled")
                    assert any("unexpected test API request" in e for e in errors)
            elif method in ("GET", "HEAD", "OPTIONS"):
                assert not errors and state["assurance"] == "verified"
                report["reads"] += 1
            else:
                # The outer action policy may still cover these writes.
                assert state["assurance"] == "verified"
                report["outside"] += 1
    for status in ("skipped", "aborted", "not_run"):
        data = deepcopy(events)
        data[events.index(end)]["status"] = status
        errors = ui_plan_errors(LoadedRun.from_events(data), plan)
        report["interrupted"] += bool(errors)
        if require:
            assert any(status in e for e in errors)
    print(dict(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    review(args.root / "test_read_only_initial_state_a0", "expect_enabled", args.require)
    review(args.root / "joint0", "expect_together", args.require)
