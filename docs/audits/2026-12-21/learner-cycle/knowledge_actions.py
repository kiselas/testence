"""Exercise the actual CORE-285 action windows without trusting a positive UI result alone."""

from time import perf_counter
from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner
from stand.probe_first import check_bindings
from stand.probe_knowledge import Knowledge


def audit(plan, events):
    count = check_bindings(plan, events)
    errors = actions(plan, events)
    check(not errors, f"unexpected action failures {sorted(errors)}")
    steps = [
        e
        for e in events
        if e["kind"] == "step.start"
        and (e.get("operation") or {}).get("method") in ("fill", "click")
        and e.get("target", "").startswith(
            ("css='.knowledge", "css='.material", "css='.document", "css='.close")
        )
    ]
    rejected = 0
    start = perf_counter()
    for step in steps:
        key = step["step"]
        removed = [e for e in events if e.get("step") != key]
        altered = [dict(e, operation={"method": "verify"}) if e is step else e for e in events]
        for trial in (removed, altered):
            failures = actions(plan, trial)
            check(bool(failures), f"borrowed {key}")
            rejected += 1
    print(
        count,
        "UI matched",
        len(steps),
        "actions",
        rejected,
        "rejected",
        round((perf_counter() - start) * 1000, 2),
        "ms",
    )  # noqa: T201
    check(len(steps) == 19, "unexpected action count")
    return count


if __name__ == "__main__":
    Knowledge.modes = ("base", "recovery")
    with patch.object(probe_learner, "check_bindings", audit):
        probe_learner.run(rebuild=False, scenario=Knowledge)
