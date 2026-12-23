"""Falsify reviewed action intervals and attempt evidence in synthetic ledger copies."""

import argparse
import json
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def review(root, name, test, require):
    path = root / name
    approved = load_plan(path / ("plan.json" if test == "lock" else "approved.json"))
    for directory in sorted((path / "runs").iterdir()):
        if directory.name.endswith("-collection"):
            continue
        events = load_run(directory)
        if any(e["kind"] == "test.start" and e["test"].endswith(test) for e in events):
            break
    else:
        raise AssertionError(test)
    source = LoadedRun.from_events(events)
    assert not ui_plan_errors(source, approved)
    times = []
    for _ in range(250):
        before = perf_counter_ns()
        errors = ui_plan_errors(source, approved)
        times.append((perf_counter_ns() - before) / 1e3)
        assert not errors

    def inspect(variant, rows, attempt_check=False):
        run = LoadedRun.from_events(rows)
        attempt = [e for e in rows if e.get("test")]
        end = next(e for e in attempt if e["kind"] == "test.end")
        status = evaluate_attempt(attempt, end)["assurance"]
        errors = ui_plan_errors(run, approved)
        print(json.dumps(dict(variant=variant, status=status, errors=errors)))
        if require:
            assert errors and (not attempt_check or status == "unverified")

    print(json.dumps(dict(run=directory.name, review_us=median(times))))
    if test == "lock":
        for key in ("before", "after"):
            for fault in ("numeric", "api", "missing", "extra"):
                rows = deepcopy(events)
                item = next(e for e in rows if e.get("assertion_id") == "a." + key)
                flag = item["expected"]["enabled"]
                if fault == "numeric":
                    item["actual"]["enabled"] = int(flag)
                elif fault == "api":
                    item["actual"] = {"status": 200}
                elif fault == "missing":
                    del item["actual"]["enabled"]
                else:
                    for side in ("expected", "actual"):
                        item[side]["status"] = 200
                inspect(key + "-" + fault, rows, True)
    else:
        for index in (0, 1):
            for point in ("after-fill", "after-click", "result"):
                rows = deepcopy(events)
                end = [
                    e
                    for e in rows
                    if e["kind"] == "step.end"
                    and e.get("operation", {}).get("method")
                    == {"after-fill": "fill", "after-click": "click", "result": "expect_text"}[
                        point
                    ]
                ][index]
                rows.insert(
                    rows.index(end) + int(point != "result"),
                    {**end, "kind": "api.request", "method": "POST", "event_id": "controller:9999"},
                )
                inspect(str(index) + "-" + point, rows)
        for fault in ("duplicate", "integer", "optional"):
            rows = deepcopy(events)
            start = next(e for e in rows if e["kind"] == "test.start")
            last = start["assertions"][-1]
            if fault == "duplicate":
                start["assertions"].append({**last, "required": False})
                rows = [e for e in rows if e.get("assertion_id") != last["id"]]
            else:
                last["required"] = 1 if fault == "integer" else False
            inspect(fault, rows, fault != "optional")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    review(args.root, "test_read_only_initial_state_a0", "lock", args.require)
    review(args.root, "two-saves0", "test_save[True]", args.require)
