"""S8-175. Compare six Playwright calls with one synchronous read of the same visible lists."""

from functools import partial
from time import perf_counter

from back import indexed, reference
from playwright.sync_api import Locator, Page, expect
from rehearsal import actions, check
from stand import banquet_roster as data
from stand import probe_roster as probe
from stand.probe_first import rehearse

from testence.contracts import PlanSpec

REPEATS = 12
COUNT = 77


def separate(sheets: Locator) -> list:
    return [sheets.nth(i).evaluate_all(data.CHECK_SHEETS)[0] for i in range(len(data.NAMES))]


def together(sheets: Locator) -> list:
    return sheets.evaluate_all(data.CHECK_SHEETS)


def measure(page: Page) -> None:
    sheets = page.locator(data.SHEETS)
    expect(sheets).to_have_count(len(data.NAMES))
    cell = sheets.last.locator(".serving-guest-list li").last
    for fault in ("clean", "last", "hidden"):
        wanted = data.sheets()
        if fault == "last":
            wanted[-1][3][-1] = data.MOBILE[-1]
            cell.evaluate("(el,v)=>el.textContent=v", data.MOBILE[-1])
        if fault == "hidden":
            wanted[-1][-1] = False
            cell.evaluate("el=>el.style.opacity='0'")
        try:
            check(separate(sheets) == together(sheets) == wanted, "Unequal preflight")
            for read in (separate, together, together, separate):
                start = perf_counter()
                results = [read(sheets) for _ in range(REPEATS)]
                seconds = perf_counter() - start
                check(all(s == wanted for s in results), "Different observations")
                print("sample", fault, read.__name__, round(seconds, 5), flush=True)  # noqa: T201
        finally:
            cell.evaluate(
                "(el,v)=>{el.style.removeProperty('opacity');el.textContent=v}", data.NAMES[-1][-1]
            )
        check(together(sheets) == data.sheets(), "Recovery failed")


def verify(plan: PlanSpec, events: list[dict]) -> None:
    check(not actions(plan, events), "Missing action")
    matrix = indexed(plan, events)
    check(matrix == reference(plan, events), "Audit mismatch")
    check(len(matrix) == COUNT and all(matrix.values()), "Unbound action")
    saves = sorted(
        pos for pos in matrix if events[pos]["target"] == "role='button' name='Сохранить'"
    )
    keys = ["t1", "t2", "t3", "t4", "t5", "t6", "edit"]
    for pos, key in zip(saves[4:], keys, strict=True):
        prefix = f"{probe.test.CLAIM}.{key}."
        required = {
            a.id for a in plan.assertions if a.id.startswith((prefix + "name", prefix + "saved"))
        }
        check(required and matrix[pos] == required, "A save crossed the table boundary")
    print("sample audit", len(matrix), "saves", len(keys), flush=True)  # noqa: T201


if __name__ == "__main__":
    rehearse(
        "roster",
        probe.bundle(journey=True),
        partial(probe.trial, benchmark=measure),
        separate=False,
        review=verify,
    )
