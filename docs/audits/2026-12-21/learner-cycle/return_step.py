"""CORE-248. Mutate copies of UI events from a Vue rehearsal. No live evidence is saved."""

from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner
from stand.probe_first import check_bindings
from stand.probe_history import History

from testence.ui_policy import ui_rules


def inspect(plan, events):
    count = check_bindings(plan, events)
    check(not actions(plan, events), "unmatched original action")
    rules = ui_rules(plan)
    steps = [e for e in events if e["kind"] == "step.start"]
    back = [
        e["step"]
        for e in steps
        if e.get("target") == """css='.player-page a.back-link[href="/learning"]'"""
    ]
    check(len(back) == 1, "one return")
    missing = [e for e in events if e.get("step") != back[0]]
    expected = {f"training-learner.ru.core-248.{key}" for key in ("returned", "still")}
    check(actions(plan, missing) == expected, "earlier overview cannot prove a return")
    login = [e["step"] for e in steps if e.get("target") == "role='button' name='Войти'"]
    check(len(login) == 1, "one login")
    check(
        actions(plan, [e for e in events if e.get("step") != login[0]]) == set(rules),
        "missing login",
    )
    for key in expected:
        for change in ({"oracle_kind": "api"}, {"outcome": "failed"}):
            edited = [dict(e, **change) if e.get("assertion_id") == key else e for e in events]
            try:
                check_bindings(plan, edited)
            except AssertionError:
                continue
            raise ValueError("missed UI substitution")
    print(count, "UI bindings, missing return rejected for both results, 4 UI substitutions caught")  # noqa: T201
    return count


if __name__ == "__main__":
    with patch.object(probe_learner, "check_bindings", inspect):
        probe_learner.run(rebuild=False, scenario=History)
