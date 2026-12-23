"""Compare original UI policy with context ownership on synthetic copies only."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

from actor_review import TRIALS, devices, exchange, inputs, require

from testence.contracts import PlanSpec
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors


def proposal(suite, number):
    name, case, _ = TRIALS[number]
    raw = (suite / "specs" / f"{name}.md").read_text(encoding="utf-8")
    doc = json.loads(raw.split("```testence-planspec", 1)[1].split("```", 1)[0])
    rules = doc["x-testence-ui"]
    base = case + "."
    if number != 442:
        rules[base + "guest.pending"]["context_from"] = base + "guest.action"
    else:
        for name in ("urgent", "proposal", "rejected", "guest.balance", "resolved", "after"):
            rule = rules[base + name]
            rule["actions_after"] = base + "cancelled"
            rule["context_from"] = base + ("before" if name in {"resolved", "after"} else "card")
            for i, action in enumerate(rule["actions"]):
                action["context_from"] = base + ("before" if i == 0 else "card")
    return PlanSpec.from_dict(doc, digest=f"synthetic-only-{number}")


def synthetic(ledger, plan):
    # Never write an altered event or use this copy for assurance.
    run = LoadedRun.from_events(
        [e | {"plan_digest": plan.digest} if e["kind"] == "test.start" else e for e in ledger]
    )
    require(not run.integrity_errors, "synthetic event integrity")
    return run


def controls(number, events, ledger, original, candidate, baseline):
    targets = {440: ["s35"], 441: ["s33"], 442: ["s72", "s79", "s81", "s89"]}[number]
    hits = 0
    for target in targets:
        start = next(e for e in events if e["kind"] == "step.start" and e["step"] == target)
        for ctx in devices(events):
            if ctx == start["operation"]["browser_context"]:
                continue
            altered = exchange(ledger, target, ctx)
            old = LoadedRun.from_events(altered)
            require(
                not old.integrity_errors and ui_plan_errors(old, original) == baseline,
                "changed control",
            )
            errors = ui_plan_errors(synthetic(altered, candidate), candidate)
            require(set(baseline) <= set(errors), "original defect disappeared")
            expected = {"guest.pending"}
            if number == 442:
                expected = {"rejected", "guest.balance", "resolved", "after"}
                if target != "s89":
                    expected.update({"urgent", "proposal"})
            actual = set(errors) - set(baseline)
            require(
                len(actual) == len(expected)
                and all(
                    any(
                        f" / {TRIALS[number][1]}.{name}: missing ordered UI action" in error
                        and "browser context of" in error
                        for error in actual
                    )
                    for name in expected
                ),
                "incorrect mutation attribution",
            )
            hits += 1
    require(hits == (12 if number == 442 else 2), "unexpected number of controls")
    return hits


def main(suite, legacy):
    for number in TRIALS:
        original, events, ledger, baseline = inputs(suite, number)
        run = LoadedRun.from_events(ledger)
        modes = {"original": (run, original)}
        hits = 0
        if not legacy:
            candidate = proposal(suite, number)
            mismatch = ui_plan_errors(run, candidate)
            require(
                len(mismatch) == 1 and "changed approved UI plan" in mismatch[0],
                "digest not enforced",
            )
            modes["scoped"] = (synthetic(ledger, candidate), candidate)
            hits = controls(number, events, ledger, original, candidate, baseline)
        samples = {name: [] for name in modes}
        for i in range(-20, 300):
            for name in list(modes) if i % 2 else list(reversed(modes)):
                trial, plan = modes[name]
                start = perf_counter_ns()
                errors = ui_plan_errors(trial, plan)
                elapsed = perf_counter_ns() - start
                require(errors == baseline, "baseline errors changed")
                if i >= 0:
                    samples[name].append(elapsed / 1000)
        require(ui_plan_errors(run, original) == baseline, "original changed")
        print(
            json.dumps(
                {
                    "run": number,
                    "detected": hits,
                    "microseconds": {
                        name: {
                            "median": round(statistics.median(times), 2),
                            "p95": round(sorted(times)[284], 2),
                        }
                        for name, times in samples.items()
                    },
                }
            )
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:] == ["--legacy"])
