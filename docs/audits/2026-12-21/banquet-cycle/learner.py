"""S8-178. Test action attribution on in-memory synthetic CORE-249 rehearsals."""

from pathlib import Path
from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner as probe

from testence.contracts import load_plan
from testence.ui_policy import ui_rules


def main() -> None:
    plan = load_plan(Path("specs/learner-access.md"))
    run_trial = probe.trial
    results = []

    def observe(ex, page, mode, events) -> None:
        run_trial(ex, page, mode, events)
        if mode == "granted":
            return
        count = probe.check_bindings(plan, events)
        check(
            count == probe.UI_BINDINGS and not actions(plan, events), "unexpected UI/action issue"
        )
        starts = [e for e in events if e["kind"] == "step.start"]
        login = [e["step"] for e in starts if e.get("target") == "role='button' name='Войти'"]
        check(len(login) == 1, "login count")
        without_login = [e for e in events if e.get("step") != login[0]]
        check(
            actions(plan, without_login) == set(ui_rules(plan)),
            "missing login must affect all UI bindings",
        )
        # Identify this known synthetic step for the experiment only. Intent cannot prove a goto.
        direct = [
            e["step"]
            for e in starts
            if e.get("intent") == "Открыть кабинет сотрудника по прямой ссылке"
        ]
        check(len(direct) == int(mode != "omitted"), "direct step count")
        if direct:
            without_navigation = [e for e in events if e.get("step") != direct[0]]
            check(
                not actions(plan, without_navigation), "revisit once navigation is a bound action"
            )
        failed = [
            e["assertion_id"]
            for e in events
            if e["kind"] == "assertion" and e["outcome"] == "failed"
        ]
        suffix = {"omitted": "route", "flash": "denied"}.get(mode)
        check(
            failed == ([f"{probe.test.CLAIM}.{suffix}"] if suffix else []), "wrong failed assertion"
        )
        results.append(mode)
        print(mode, count, "UI matched", len(direct), "direct step", suffix or "clean")  # noqa: T201

    with patch.object(probe, "trial", observe):
        probe.run(rebuild=False)
    check(results == ["base", "omitted", "flash", "recovery"], "missing trials")


if __name__ == "__main__":
    main()
