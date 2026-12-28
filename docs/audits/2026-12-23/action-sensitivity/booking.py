"""CORE-359 proposal. Compare action windows only. No run is rewritten or approved."""

import argparse
import json
from pathlib import Path

from matrix import ensure, matrix, partition
from pairs import pairs

from testence.contracts import load_plan
from testence.ui_policy import ui_rules

ID = "booking.ru.core-359"
STAGES = ("first", "repeat", "limit")
SUBMIT = "role='button' name='Записаться'"
PLUS = "role='button' name='+'"
ACCEPT = "role='button' name='Принять'"
NAME = "role='textbox' name='Имя'"
PHONE = "role='textbox' name='Телефон'"


def negative_control(trial):
    """Without a boundary, any one of two submissions can satisfy a lone repeat rule."""
    test, events, rules, steps, seen = trial
    aid = f"{ID}.repeat.result"
    weak = dict(rules[aid])
    weak.pop("actions_after")
    _, found = pairs((test, events, {aid: weak}, steps, seen))
    expected = [
        [e["seq"] for e in events if e["kind"] == "step.start" and e.get("target") == target][:2]
        for target in (NAME, PHONE, SUBMIT)
    ]
    ensure(sorted(item["seq"] for item in found) == sorted(expected), "missed joint refusal")
    ensure(all(item["lost"] == [aid] for item in found), "wrong refusal attribution")
    ensure(not pairs(trial)[1], "reviewed action still masks a peer")
    return len(found)


def compare(group, candidate):
    test, events, rules, steps, seen = group
    ensure(test["case_id"] == ID and not rules, "different original")
    base, errors, _ = matrix(group, fast=False)
    ensure(not any(base.values()) and not errors, "original plan changed")
    expanded = ui_rules(candidate)
    ensure(set(steps) == set(expanded), "missing UI rule")
    for aid, rule in expanded.items():
        ensure(rule["target"] == seen[aid]["expected"]["target"], "target changed")
        ensure(rule["check"] == steps[aid]["operation"]["method"], "check changed")
    reviewed = {aid: r for aid, r in expanded.items() if r.get("actions")}
    trial = test, events, reviewed, steps, seen
    observed = matrix(trial, fast=False)
    ensure(observed == matrix(trial, fast=True), "sensitivity differs")
    results, errors, _ = observed
    ensure(not errors and results.keys() == base.keys(), "original actions missing")
    expected = {PLUS: "guests", ACCEPT: "guests", NAME: "result", PHONE: "result", SUBMIT: "result"}
    hits = {target: 0 for target in expected}
    omitted = []
    for index in sorted(results):
        target = events[index]["target"]
        if target not in expected:
            ensure(not results[index], "unexpected extra rule")
            omitted.append(events[index]["seq"])
            continue
        stage = STAGES[hits[target]]
        key = f"{ID}.{stage}.{expected[target]}"
        hits[target] += 1
        # The negative UI control already failed. No second failure is credited there.
        wanted = [key] if seen[key]["outcome"] == "passed" else []
        ensure(results[index] == wanted, "wrong action window")
    ensure(hits == {ACCEPT: 1, PLUS: 3, NAME: 3, PHONE: 3, SUBMIT: 3}, "incomplete journey")
    return {
        "run": test["run_id"],
        "eligible": len(base),
        "original": 0,
        "sensitive": sum(bool(v) for v in results.values()),
        "outside_static_targets": omitted,
        "synthetic_pairs": negative_control(trial),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="Directory with the original 39647237 plan")
    parser.add_argument("--specs", type=Path, default=Path("specs"))
    args = parser.parse_args()
    name = "booking-waitlist.md"
    original = load_plan(args.original / name)
    candidate = load_plan(args.specs / name)
    ensure(not ui_rules(original), "expected original plan")
    for field in ("project_id", "id", "title", "assertions", "scenarios", "claims", "source"):
        ensure(getattr(original, field) == getattr(candidate, field), "changed " + field)
    extra = dict(candidate.extensions or {})
    extra.pop("x-testence-ui")
    ensure(extra == (original.extensions or {}), "other extensions changed")
    for n in (485, 486, 487):
        (group,) = partition(Path(f"runs/nd058-{n}"), args.original)
        print(json.dumps(compare(group, candidate)))


if __name__ == "__main__":
    main()
