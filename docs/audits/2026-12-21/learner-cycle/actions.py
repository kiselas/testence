"""Compare CORE-282 actions on copies of in-memory synthetic receipts."""

from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner
from stand.probe_first import check_bindings
from stand.probe_resume import Resume, ui


def observe(plan, events):
    count = check_bindings(plan, events)
    check(not actions(plan, events), "unexpected missing click")
    (menu,) = [
        e["step"]
        for e in events
        if e["kind"] == "step.start"
        and e.get("target") == """css='aside.sidebar nav a.nav-link[href="/learning"]'"""
    ]
    missing = actions(plan, [e for e in events if e.get("step") != menu])
    check(
        missing
        == {ui.CLAIM + "." + k for k in ("today", "name", "half", "bar", "deadline", "continue")},
        "missing menu",
    )
    buttons = [
        e["step"]
        for e in events
        if e["kind"] == "step.start"
        and e.get("target") == "role='button' name='Проверить ответ'"
        and (e.get("operation") or {}).get("method") == "click"
    ]
    check(len(buttons) == 2, "expected two submissions")
    for step in buttons:
        altered = [e for e in events if e.get("step") != step]
        errors = actions(plan, altered)
        print(
            "removed",
            step,
            "rejected",
            len(errors),
            "UI steps",
            sorted(k.split(".")[-1] for k in errors)[:6],
        )  # noqa: T201
        restored = {
            f"{phase}.{field}"
            for phase in ("reload", "mobile")
            for field in (
                "course",
                "lesson",
                "position",
                "progress",
                "locked",
                "text",
                "list",
                "one",
                "question",
                "fresh",
            )
        }
        expected = (
            {"wrong", "retry", "uncredited", "afterwrong"} | restored
            if step == buttons[0]
            else {"answered", "skipped", "ready"}
        )
        check(
            errors == {ui.CLAIM + "." + key for key in expected},
            "borrowed submit click or wrong scope",
        )
    print(count, "UI matched")  # noqa: T201
    return count


if __name__ == "__main__":
    with patch.object(probe_learner, "check_bindings", observe):
        probe_learner.run(rebuild=False, scenario=Resume)
