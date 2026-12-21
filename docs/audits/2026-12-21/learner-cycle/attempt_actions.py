"""Remove each business click in isolation on a copy of the real Vue rehearsal receipt."""

from time import perf_counter
from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner
from stand.probe_assessment import Assessment
from stand.probe_first import check_bindings


def observe(plan, events):
    count = check_bindings(plan, events)
    check(not actions(plan, events), "unexpected missing click")
    clicks = [
        e["step"]
        for e in events
        if e["kind"] == "step.start"
        and (e.get("operation") or {}).get("method") == "click"
        and e.get("target", "").startswith("css=")
    ]
    lost = []
    start = perf_counter()
    for click in clicks:
        errors = actions(plan, [e for e in events if e.get("step") != click])
        lost.append(len(errors))
    print(
        "removed",
        len(clicks),
        "rejected",
        sum(bool(n) for n in lost),
        "affected",
        lost,
        "ms",
        round((perf_counter() - start) * 1000),
    )  # noqa: T201
    # Eight clicks to pass, nine each for limit and cooldown, four on the expired attempt.
    check(len(clicks) == 8 + 9 + 9 + 4 and all(lost), "a click was borrowed")
    print(count, "UI matched")  # noqa: T201
    return count


if __name__ == "__main__":
    with patch.object(probe_learner, "check_bindings", observe):
        probe_learner.run(rebuild=False, scenario=Assessment)
