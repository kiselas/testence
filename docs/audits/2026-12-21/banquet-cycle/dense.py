"""Compare fresh rectangle reuse inside one SVG reading on CORE-462."""

from functools import partial
from time import perf_counter

from playwright.sync_api import Page
from rehearsal import actions, check
from stand import probe_dense as probe
from stand.banquet_dense_map import EXPECTED, MEASURE
from stand.probe_first import rehearse

from testence.contracts import PlanSpec

REPEATS = 8


def repeated() -> str:
    """Recreate the pairwise DOM reads used by the original Vue audit, with all new checks."""
    before = MEASURE
    for old, new in (
        ("[i,read(el,i,kind),kind]", "[i,read(el,i,kind),kind,el]"),
        ("[i,label]", "[i,label,name]"),
        (
            "names.flatMap(([i,r])=>shapes.filter(([,b])=>hit(r,b))",
            "names.flatMap(([i,,a])=>shapes.filter(([,,,b])=>hit(a.getBoundingClientRect(),b.getBoundingClientRect()))",
        ),
    ):
        check(before.count(old) == 1, "Geometry source changed")
        before = before.replace(old, new)
    return before


def measure(page: Page) -> None:
    svg = page.locator(probe.test.MAP)
    check(svg.locator(".map-table .map-name").count() == 16, "Unexpected number of labels")
    check(svg.locator(".map-table > g > rect").count() == 152, "Unexpected number of shapes")
    last = svg.locator(".map-table").last.locator(".map-name")
    before = repeated()
    width = page.viewport_size["width"]
    for collision in (False, True):
        previous = last.get_attribute("y")
        if collision:
            last.evaluate("el=>el.setAttribute('y','42')")
        try:
            reference = svg.evaluate(MEASURE, False)
            check(reference == svg.evaluate(before, False), "Unequal preflight")
            geometry = reference["snapshot"]
            if collision:
                check([16, 16, "chair"] in geometry["seats"], "Missing last label collision")
                check({**geometry, "seats": []} == EXPECTED, "Unexpected extra control effect")
            else:
                check(geometry == EXPECTED, "Incorrect clean layout")
            for cached in (False, True, True, False):
                code = MEASURE if cached else before
                start = perf_counter()
                results = [svg.evaluate(code, False) for _ in range(REPEATS)]
                seconds = perf_counter() - start
                check(all(s == reference for s in results), "Measurement changed")
                print("sample", width, int(collision), int(cached), round(seconds, 5), flush=True)  # noqa: T201
        finally:
            if collision:
                last.evaluate("(el,y)=>el.setAttribute('y',y)", previous)
    check(svg.evaluate(MEASURE, False)["snapshot"] == EXPECTED, "Missing recovery")


def verify(plan: PlanSpec, events: list[dict]) -> None:
    failures = actions(plan, events)
    check(not failures, f"Unexpected missing actions {sorted(failures)}")
    plus = [
        e["step"]
        for e in events
        if e["kind"] == "step.start" and e.get("target") == "role='button' name='Увеличить план'"
    ]
    check(len(plus) == 4, "Expected four desktop zoom actions")
    removed = [event for event in events if event.get("step") != plus[-1]]
    check(
        actions(plan, removed) == {probe.test.CLAIM + ".desktop.zoom3"},
        "Earlier click satisfied final zoom",
    )


def main() -> None:
    rehearse(
        "dense",
        probe.bundle(journey=True),
        partial(probe.trial, benchmark=measure),
        separate=False,
        review=verify,
    )


if __name__ == "__main__":
    main()
