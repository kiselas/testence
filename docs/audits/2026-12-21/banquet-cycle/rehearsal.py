"""Compare sequential synthetic CORE-460 rehearsals. Never create or approve a replay."""

from time import perf_counter

from stand import probe_first

from testence.assurance import ui_steps
from testence.contracts import PlanSpec
from testence.ui_policy import _action_error, _action_index, ui_rules


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def actions(plan: PlanSpec, events: list[dict]) -> set[str]:
    steps = ui_steps(events)
    rules = ui_rules(plan)
    seen = {e["assertion_id"]: e for e in events if e["kind"] == "assertion"}
    spans, index = _action_index(events)
    return {
        key
        for key, rule in rules.items()
        if key not in steps
        or not rule.get("actions")
        or _action_error(rule, steps[key], steps, seen, spans, index, events)
    }


def review(plan: PlanSpec, events: list[dict]) -> None:
    """A missing second save cannot borrow the first save, even when both use one button."""
    errors = actions(plan, events)
    check(not errors, f"Unexpected action failures {sorted(errors)}")
    saves = [
        e
        for e in events
        if e["kind"] == "step.start" and e.get("target") == "role='button' name='Сохранить шаблон'"
    ]
    check(len(saves) == 2, "Expected two original save actions")
    missing = [e for e in events if e.get("step") != saves[1]["step"]]
    expected = {"active.saved", "return.form", "return.picker", "return.submit"}
    check(
        actions(plan, missing) == {probe_first.test.CLAIM + "." + k for k in expected},
        "Wrong save boundary",
    )
    # Change only a copy of the in-memory synthetic trace. Do not edit the approved plan.
    picker = probe_first.test.CLAIM + ".return.picker"
    for change in ({"oracle_kind": "api"}, {"outcome": "failed"}):
        altered = [dict(e, **change) if e.get("assertion_id") == picker else e for e in events]
        try:
            probe_first.check_bindings(plan, altered)
        except AssertionError:
            continue
        raise ValueError("Missed altered UI proof")


def main() -> None:
    assets = probe_first.bundle(listing=True)
    for i, separate in enumerate((True, False, False, True), 1):
        start = perf_counter()
        probe_first.run(assets, separate=separate, review=review)
        print(i, "fresh" if separate else "reset", round(perf_counter() - start, 3), flush=True)  # noqa: T201


if __name__ == "__main__":
    main()
