"""Bounded reuse of a Playwright query plan, never the element or its fingerprint."""

import argparse
import json
from collections import Counter, OrderedDict
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from inventory import candidate
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator

from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import read_serial_ledger

SAVE = Target("role", "button", name="Save")
ROW = Target("css", '.row:has(strong:text-is("Item 0"))')
IN_ROW = replace(SAVE, within=ROW)
LABEL = Target("label", "Amount", within=ROW)
LIMIT = 16


class Queries:
    """One instance per synthetic test. Retain at most 16 unresolved selectors."""

    def __init__(self, engine):
        self.engine = engine
        self.page = None
        self.plans = OrderedDict()
        self.counts = Counter()

    def clear(self):
        self.plans.clear()
        self.page = None

    def compile(self, page, target):
        engine = self.engine
        locator = engine._locate(target)
        if target.within is not None:
            locator = outcome_snapshot.scoped_row(page, locator, target, engine._locate)
            if locator is None:
                return None
        # Same three arms as outcome_snapshot.fingerprint. Locators are lazy.
        return (
            page.locator("testence_scan=start")
            .or_(locator.first.locator("testence_scan=fingerprint"))
            .or_(page.locator("testence_scan=end"))
        )

    def read(self, target):
        engine = self.engine
        page = engine._require_page()
        if page is not self.page or engine._tracing or page is not engine._scope:
            self.clear()
        if (
            engine._tracing
            or page is not engine._scope
            or target.kind not in ("role", "label")
            or target.nth is not None
            or target.within is not None
            and target.within.kind != "css"
        ):
            self.counts["fallback"] += 1
            return engine.element_fingerprint(target)
        self.page = page
        if target in self.plans:
            self.plans.move_to_end(target)
            self.counts["hit"] += 1
        else:
            plan = self.compile(page, target)
            if plan is None:
                self.counts["fallback"] += 1
                return engine.element_fingerprint(target)
            if len(self.plans) == LIMIT:
                self.plans.popitem(last=False)
            self.plans[target] = plan
            self.counts["miss"] += 1
        raw = self.plans[target].get_attribute("data-scan", timeout=500)
        fp = json.loads(raw) if raw else None
        return fp if engine._valid_fingerprint(fp) else {}


def inventory(root):
    # Descriptions in the sanitized ledger estimate opportunities only.
    counts = Counter()
    opened = {}
    recent = OrderedDict()
    events = read_serial_ledger(root)
    assert events[0]["kind"] == "run.start" and events[-1]["kind"] == "run.end"
    for e in events:
        if e["kind"] in ("test.start", "test.end"):
            assert not opened
            recent.clear()
            counts[e["kind"]] += 1
        if e["kind"] not in ("step.start", "step.end"):
            continue
        key = (e["proof_id"], e["step"])
        if e["kind"] == "step.start":
            assert key not in opened
            opened[key] = e.get("target") or ""
            continue
        target = opened.pop(key)
        if e["status"] != "ok" or not target or e.get("fingerprint_kept"):
            continue
        counts["with_target"] += 1
        kind = target.partition("=")[0]
        if kind not in ("role", "label") or " nth=" in target:
            continue
        if " within=(" in target:
            if not candidate(target, kind):
                continue
            kind += ".within"
        counts[kind] += 1
        if target in recent:
            counts[kind + ".repeat"] += 1
            recent.move_to_end(target)
        else:
            if len(recent) == LIMIT:
                recent.popitem(last=False)
            recent[target] = None
    assert not opened and counts["test.start"] == counts["test.end"] > 0
    print("inventory", root.name, dict(counts))
    return counts


def row(i):
    return (
        f'<article class="row"><strong>Item {i}</strong>'
        f'<button id="save-{i}">Save</button>'
        f'<label>Amount<input id="amount-{i}"></label></article>'
    )


def controls(engine):
    page = engine._require_page()
    plans = Queries(engine)
    observed = 0
    calls = []
    original = Locator.get_attribute

    def counted(self, name, **kwargs):
        calls.append((name, kwargs))
        return original(self, name, **kwargs)

    def verify(target, expected):
        nonlocal observed
        native = engine._locate(target).evaluate_all(engine._FIRST_FINGERPRINT) or {}
        assert native.get("id") == expected
        current = engine.element_fingerprint(target)
        calls.clear()
        with patch.object(Locator, "get_attribute", counted):
            actual = plans.read(target)
        assert calls == [("data-scan", {"timeout": 500})]
        assert native == actual == current
        observed += 1

    page.set_content("<!doctype html>" + row(0) + row(1))
    for target, expected in [(SAVE, "save-0"), (IN_ROW, "save-0"), (LABEL, "amount-0")]:
        verify(target, expected)
    page.evaluate("""() => {
      const before=document.querySelector('#save-0');
      const after=before.cloneNode(true);
      after.id='updated';after.className='after';before.replaceWith(after);
      document.querySelector('#amount-0').id='changed';
    }""")
    verify(IN_ROW, "updated")
    verify(SAVE, "updated")
    verify(LABEL, "changed")
    page.evaluate("""() => {
        const first=document.querySelector('button');
        const other=first.cloneNode(true);other.id='earlier';first.before(other);
        window.inputs=0;
        document.addEventListener('click',()=>window.inputs++);
    }""")
    verify(IN_ROW, "earlier")
    assert engine._locate(IN_ROW).count() == 2
    try:
        engine.click(IN_ROW)
    except PlaywrightError as error:
        assert "strict mode violation" in str(error)
    else:
        raise AssertionError("ambiguous action accepted")
    assert page.evaluate("window.inputs") == 0
    page.evaluate("document.querySelector('.row').remove()")
    verify(IN_ROW, None)
    verify(LABEL, None)
    verify(SAVE, "save-1")
    page.set_content("<!doctype html><main></main>")
    page.evaluate(
        "html=>document.querySelector('main').attachShadow({mode:'open'}).innerHTML=html", row(0)
    )
    verify(IN_ROW, "save-0")
    verify(LABEL, "amount-0")
    page.goto("about:blank")
    page.set_content("""<!doctype html><button id="top">Save</button>
        <iframe srcdoc="<button id='inside'>Save</button>"></iframe>""")
    verify(SAVE, "top")
    with engine.frame(Target("css", "iframe")):
        assert plans.read(SAVE) == engine.element_fingerprint(SAVE)
        assert plans.read(SAVE)["id"] == "inside" and not plans.plans
    verify(SAVE, "top")
    sibling = page.context.new_page()
    try:
        sibling.set_content('<button id="sibling">Save</button>')
        engine.switch_page(page.context.pages.index(sibling))
        verify(SAVE, "sibling")
    finally:
        engine.switch_page(page.context.pages.index(page))
        sibling.close()
    verify(SAVE, "top")
    with patch.object(engine, "_tracing", True):
        assert plans.read(SAVE)["id"] == "top" and not plans.plans
    assert plans.read(replace(SAVE, nth=0))["id"] == "top" and not plans.plans
    for i in range(LIMIT + 1):
        verify(replace(SAVE, name=f"absent {i}"), None)
    assert len(plans.plans) == LIMIT and replace(SAVE, name="absent 0") not in plans.plans
    assert plans.counts["hit"] > 0 and plans.counts["fallback"] == 4
    plans.clear()
    print("controls", observed, dict(plans.counts), flush=True)


def series(engine, n, pairs, reverse):
    page = engine._require_page()
    page.set_content(
        '<!doctype html><button id="solo">Confirm</button>' + "".join(map(row, range(n)))
    )
    direct = replace(SAVE, name="Confirm")
    ordered = [
        replace(IN_ROW, within=replace(ROW, value=f'.row:has(strong:text-is("Item {i}"))'))
        for i in range(20)
    ]
    for label, sequence in (
        ("role", [direct] * 10),
        ("within", [IN_ROW, LABEL] * 5),
        ("eviction", ordered),
    ):
        reference = [engine._locate(t).evaluate_all(engine._FIRST_FINGERPRINT) for t in sequence]
        assert all(reference)
        samples = []
        for i in range(-1, pairs):
            times = [None, None]
            first = (i + int(reverse)) % 2
            for arm in (first, 1 - first):
                plans = Queries(engine)
                read = plans.read if arm else engine.element_fingerprint
                start = perf_counter_ns()
                result = [read(t) for t in sequence]
                times[arm] = (perf_counter_ns() - start) / 1e6
                assert result == reference
                if arm:
                    assert plans.counts["miss"] == len(set(sequence))
                    assert plans.counts["hit"] == len(sequence) - len(set(sequence))
                    assert not plans.counts["fallback"]
                plans.clear()
            if i >= 0:
                samples.append(times)
        a, b = zip(*samples, strict=True)
        print(
            n,
            label,
            "medians ms",
            round(median(a), 3),
            round(median(b), 3),
            "gain pct",
            round(100 * (1 - sum(b) / sum(a)), 2),
            "wins",
            sum(x > y for x, y in samples),
            flush=True,
        )
        yield dict(rows=n, label=label, reads=len(sequence), pairs=samples)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--pairs", type=int, default=10)
    parser.add_argument("--inventory-only", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if not __debug__ or version("playwright") != "1.62.0" or args.pairs < 2 or args.pairs % 2:
        raise RuntimeError("Enable assertions on Playwright 1.62.0 and use even pair counts")
    data = {"reverse": args.reverse}
    if args.ledger:
        data["counts"] = inventory(args.ledger)
    if not args.inventory_only:
        engine = PlaywrightCdpEngine(
            headed=False, debug_port=0, timeout_ms=1600, browser_channel="chromium"
        )
        try:
            engine.start()
            controls(engine)
            sizes = (500, 50) if args.reverse else (50, 500)
            data["measurements"] = [
                r for n in sizes for r in series(engine, n, args.pairs, args.reverse)
            ]
        finally:
            engine.stop()
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(data, file)


if __name__ == "__main__":
    main()
