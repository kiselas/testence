"""Count client write substitutions between a prior UI check and the result step."""

import argparse
import json
from collections import Counter
from pathlib import Path

from audit import CASES, insert

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch, ui_rules

# Reviewed step numbers in nd058-514. The select is deliberately shared.
WINDOWS = {
    "form": (5, 6, 7),
    "app.result": (26, 27, 28),
    "profile": (28, 30, 31),
    "telegram.available": (17, 30, 32),
    "max.available": (20, 30, 33),
    "telegram.result": (31, 34, 35),
}


def main(root, require):
    number, name, case, _, _, digest = CASES[1]
    plan = load_plan(root / "specs" / f"{name}.md")
    assert plan.digest == digest and number == 514
    events = load_run(root / f"runs/nd058-{number}")
    start, end = {}, {}
    for i, event in enumerate(events):
        if event["kind"] in ("step.start", "step.end"):
            edge = start if event["kind"] == "step.start" else end
            edge[int(event["step"][1:])] = i
    windows = {}
    rules = ui_rules(plan)
    for key, (prior, action, result) in WINDOWS.items():
        rule = rules[case + "." + key]
        anchor = rule.get("transition_from") or rule["actions_after"]
        assert events[start[prior] + 1]["assertion_id"] == anchor
        assert end[prior] < start[action] < end[action] < start[result]
        assert events[start[action]]["operation"]["method"] == (
            "select" if action == 30 else "click"
        )
        assert events[start[result] + 1]["assertion_id"] == case + "." + key
        windows[key] = range(end[prior] + 1, start[result] + 1)
    original = ui_plan_errors(LoadedRun.from_events(events), plan)
    assert len(original) == 4
    stats = Counter()
    for pos in range(min(start.values()), max(end.values()) + 2):
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE", "UNKNOWN"):
            run = LoadedRun.from_events(insert(events, pos, method))
            assert not run.integrity_errors
            errors = ui_plan_errors(run, plan)
            assert ui_plan_errors_batch(run, [plan, plan]) == [errors, errors]
            if method == "GET":
                assert errors == original
                stats["reads"] += 1
                continue
            expected = {key for key, scope in windows.items() if pos in scope}
            got = {
                key
                for key in WINDOWS
                if any(
                    f"{case}.{key}: unexpected test API request after " in message
                    for message in errors
                )
            }
            assert not got - expected, (pos, got, expected)
            if expected:
                stats["positions_with_write"] += 1
                stats["expected"] += len(expected)
                stats["detected"] += len(got)
                if start[34] < pos <= start[35]:
                    stats["failed_result"] += int("telegram.result" in got)
            else:
                stats["outside"] += 1
            if require:
                assert got == expected, (pos, expected - got)
    print(json.dumps(stats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    main(args.root, args.require)
