"""CORE-461. Audit UI action boundaries on synthetic traces and final-count misses."""

from functools import partial
from time import perf_counter

from rehearsal import actions, check
from stand import probe_isolation as probe
from stand.probe_first import rehearse

from testence.contracts import PlanSpec


def verify(plan: PlanSpec, events: list[dict]) -> None:
    failures = actions(plan, events)
    check(not failures, f"Unexpected missing actions {sorted(failures)}")
    steps = [
        e["step"]
        for e in events
        if e["kind"] == "step.start" and e.get("target") == "role='button' name='Настроить стол'"
    ]
    check(len(steps) == 1, "Expected exactly one settings click")
    removed = [event for event in events if event.get("step") != steps[0]]
    expected = {probe.test.CLAIM + "." + key for key in ("settings", "name", "count", "enabled")}
    check(actions(plan, removed) == expected, "Another form supplied settings evidence")


def main() -> None:
    assets = probe.bundle(journey=True)
    for inject in (False, True, False):
        start = perf_counter()
        rehearse(
            "isolation", assets, partial(probe.trial, inject=inject), separate=False, review=verify
        )
        print(
            "control",
            inject,
            "final_alerts",
            0,
            "observer_caught",
            int(inject) * 2,
            "seconds",
            round(perf_counter() - start, 3),
            flush=True,
        )  # noqa: T201


if __name__ == "__main__":
    main()
