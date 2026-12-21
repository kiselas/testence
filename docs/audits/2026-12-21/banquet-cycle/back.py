"""Authoring audit for repeated UI actions. Synthetic events only, no assurance verdict."""

from time import perf_counter

from playwright.sync_api import Page
from rehearsal import actions, check
from stand import probe_back as probe
from stand.probe_first import rehearse

from testence.assurance import ui_steps
from testence.contracts import PlanSpec
from testence.dsl.steps import Actions
from testence.ui_policy import _action_error, _action_index, ui_rules

REPEATS = 16
REQUIRED_DISPATCHES = 31
LINK = "role='link' name='← Банкеты'"


def separate(page: Page) -> dict:
    visit = probe.VISIT
    return {
        "url": page.url == visit.origin + "/banquets",
        "selected": probe.test.selected(page) == str(visit.venue),
        "row": page.locator(probe.test.ROW + " a").get_attribute("href") == visit.editor,
    }


def combined(page: Page) -> dict:
    snapshot = probe.VISIT.listing(page, direct=True, requests=[probe.VENUE])
    return {k: snapshot[k] for k in ("url", "selected", "row")}


def measure(page: Page, width: int) -> None:
    key = probe.test.STORAGE
    original = probe.test.selected(page)
    for fault in (False, True):
        try:
            if fault:
                page.evaluate("key=>localStorage.setItem(key,'0')", key)
            expected = {"url": True, "selected": not fault, "row": True}
            check(combined(page) == separate(page) == expected, "Preflight failed")
            for read in (separate, combined, combined, separate):
                start = perf_counter()
                results = [read(page) for _ in range(REPEATS)]
                seconds = perf_counter() - start
                check(all(s == expected for s in results), "Inconsistent page read")
                print("sample", width, int(fault), read.__name__, round(seconds, 5), flush=True)  # noqa: T201
        finally:
            if fault:
                page.evaluate("([key,v])=>localStorage.setItem(key,v)", [key, original])
    check(
        combined(page) == separate(page) == dict.fromkeys(("url", "selected", "row"), True),
        "No recovery",
    )


def trial(ex: Actions, page: Page, assets: dict, width: int) -> None:
    probe.trial(ex, page, assets, width)
    measure(page, width)


def reference(plan: PlanSpec, events: list[dict]) -> dict:
    """Change one dispatch per copy. Keep the boundaries of all steps, including failures."""
    _, index = _action_index(events)
    results = {}
    for spans in index.values():
        for start, end in spans:
            changed = events.copy()
            event = events[end]
            changed[end] = {**event, "operation": {**event["operation"], "dispatch": "not_called"}}
            results[start] = actions(plan, changed)
    return results


def indexed(plan: PlanSpec, events: list[dict]) -> dict:
    """Only for clean traces. A refused dispatch removes one eligible span from one bucket."""
    steps = ui_steps(events)
    rules = ui_rules(plan)
    seen = {e["assertion_id"]: e for e in events if e["kind"] == "assertion"}
    spans, index = _action_index(events)
    results = {}
    for key, entries in index.items():
        applicable = {
            aid: rule
            for aid, rule in rules.items()
            if any((a["method"], a["target"]) == key[-2:] for a in rule["actions"])
        }
        for pos, (start, _) in enumerate(entries):
            filtered = {**index, key: entries[:pos] + entries[pos + 1 :]}
            results[start] = {
                aid
                for aid, rule in applicable.items()
                if _action_error(rule, steps[aid], steps, seen, spans, filtered, events)
            }
    return results


def verify(plan: PlanSpec, events: list[dict]) -> None:
    check(not actions(plan, events), "Original UI actions incomplete")
    expected = reference(plan, events)
    check(expected == indexed(plan, events), "Refusal audit disagrees")
    check(len(expected) == REQUIRED_DISPATCHES and all(expected.values()), "Unbound click or fill")
    links = [pos for pos in sorted(expected) if events[pos]["target"] == LINK]
    check(len(links) == 2, "Expected two return clicks")
    for pos, prefix in zip(links, ("work", "paper"), strict=True):
        keys = {f"{probe.test.CLAIM}.{prefix}.{k}" for k in ("heading", "doc", "state", "sum")}
        check(expected[pos] == keys, "Earlier return covered another click")
        removed = [e for e in events if e.get("step") != events[pos]["step"]]
        check(actions(plan, removed) == keys, "Deletion did not isolate the return")
        for field in ("worker", "test", "attempt_id"):
            moved = [
                {**e, field: "another"} if e.get("step") == events[pos]["step"] else e
                for e in events
            ]
            check(actions(plan, moved) == keys, f"Borrowed return from another {field}")
    print("sample audit", len(expected), sum(bool(v) for v in expected.values()), flush=True)  # noqa: T201
    for audit in (reference, indexed, indexed, reference):
        start = perf_counter()
        for _ in range(REPEATS):
            check(audit(plan, events) == expected, "Inconsistent dispatch audit")
        print("sample audit", audit.__name__, round(perf_counter() - start, 5), flush=True)  # noqa: T201
    check(not actions(plan, events), "Audit changed the source trace")


def main() -> None:
    rehearse("back", probe.bundle(journey=True), trial, separate=False, review=verify)


if __name__ == "__main__":
    main()
