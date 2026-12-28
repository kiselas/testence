"""S8-329. Compare native :has and the diagnostic row plan for real UI actions."""

import json
import sys
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from playwright.sync_api import Error as PlaywrightError

from testence.assurance import ui_steps
from testence.dsl.steps import Actions
from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

PAIRS = 12
READS = 4
SIZES = (10, 100, 500)
PAGE = '<!doctype html><meta charset="utf-8"><p id="state">Waiting</p>'
SCRIPT = """<script>
window.actions = [];
for (const type of ['input', 'click']) {
    document.addEventListener(type, ev => {
        const el = ev.composedPath()[0];
        actions.push([type, el.id, ev.isTrusted]);
        if (type === 'click' && el.tagName === 'BUTTON') {
            const amount = el.parentNode.querySelector('input');
            if (amount && amount.value === '25') {
                document.querySelector('#state').textContent = 'Saved ' + el.id;
            }
        }
    });
}
</script>"""
CLOCK = """({
    queryAll(root, name) {
        performance.mark(name);
        return name === 'begin' ? [] : [root];
    },
    query(root, name) { return this.queryAll(root, name)[0] || null; }
})"""
STATUS = Target("css", "p#state")


def targets(i, prefix=".row"):
    row = Target("css", f'{prefix}:has(strong:text-is("Item {i}"))')
    return Target("label", "Amount", within=row), Target("role", "button", name="Save", within=row)


def fields(key):
    return f'<label>Amount<input id="a{key}"></label><button id="s{key}">Save</button>'


def row(i, key=None):
    return f'<article class="row"><strong>Item {i}</strong>{fields(i if key is None else key)}</article>'


class Engine(PlaywrightCdpEngine):
    optimized = False
    action = None
    redirects = 0

    def plan(self, target):
        native = super()._locate(target)
        if self._scope is not self._page or self._tracing or target.kind not in ("role", "label"):
            return None
        return outcome_snapshot.scoped_row(self._page, native, target, super()._locate)

    def _locate(self, target, *, unique_depth=None):
        if self.optimized and self.action is target and target.within and unique_depth is None:
            query = self.plan(target)
            if query is not None:
                self.redirects += 1
                return query
        return super()._locate(target, unique_depth=unique_depth)

    def fill(self, target, value, *, fast=False):
        assert not fast
        self.action = target
        try:
            super().fill(target, value)
        finally:
            self.action = None

    def click(self, target, *, fast=False):
        assert not fast
        self.action = target
        try:
            super().click(target)
        finally:
            self.action = None


def ids(locator):
    return locator.evaluate_all("nodes => nodes.map(n => n.id)")


def controls(engine):
    page = engine._require_page()
    amount, save = targets(1)
    results = {}

    def compare(name, expected, pair=(amount, save)):
        result = []
        for field, want in zip(pair, expected, strict=True):
            original = ids(engine._locate(field))
            actual = ids(engine.plan(field))
            assert original == actual, (name, field.kind, original, actual)
            assert sorted(original) == sorted(want), (name, original, want)
            result.append(original)
        results[name] = result

    def no_action(field):
        try:
            if field.kind == "label":
                engine.fill(field, "25")
            else:
                engine.click(field)
        except PlaywrightError as exc:
            assert "strict mode violation" in str(exc)
        else:
            raise AssertionError("ambiguous action succeeded")
        assert page.evaluate("window.actions") == []

    for arm in (False, True):
        engine.optimized = arm
        page.set_content(PAGE + row(10) + row(1) + row(1, "b") + SCRIPT)
        compare("duplicate", (["a1", "ab"], ["s1", "sb"]))
        assert results["duplicate"] == [["a1", "ab"], ["s1", "sb"]]
        no_action(amount)
        no_action(save)
        page.evaluate("document.body.prepend(document.querySelector('#sb').closest('article'))")
        compare("reordered", (["ab", "a1"], ["sb", "s1"]))
        assert results["reordered"] == [["ab", "a1"], ["sb", "s1"]]
        page.evaluate("document.querySelector('#sb').closest('article').hidden=true")
        compare("hidden", (["ab", "a1"], ["s1"]))
        no_action(amount)
        engine.click(save)
        assert page.evaluate("window.actions") == [["click", "s1", True]]

    page.set_content(PAGE + row(10) + row(1) + SCRIPT)
    page.evaluate("document.querySelector('#s1').closest('article').remove()")
    compare("absent", ([], []))
    page.evaluate("html => document.body.insertAdjacentHTML('beforeend',html)", row(1, "new"))
    compare("replaced", (["anew"], ["snew"]))
    page.set_content(PAGE + '<section class="row">' + fields("outer") + row(1) + "</section>")
    compare("nested", (["aouter", "a1"], ["souter", "s1"]))
    # A tempting nearest-parent shortcut silently drops the outer match.
    nearest = (
        page.locator('strong:text-is("Item 1")')
        .locator("xpath=..")
        .get_by_role("button", name="Save", exact=True)
    )
    assert ids(nearest) == ["s1"] and len(results["nested"][1]) == 2
    reversed_rows = page.locator(".row").and_(
        page.locator('strong:text-is("Item 1")').locator("testence_scan=ancestors")
    )
    wrong_order = ids(reversed_rows.get_by_role("button", name="Save", exact=True))
    assert sorted(wrong_order) == sorted(results["nested"][1])
    results["reverse-operands"] = wrong_order

    page.set_content(
        PAGE + '<article class="row"><strong>Item 1</strong>'
        "<strong>Item 1</strong>" + fields("twice") + "</article>"
    )
    compare("repeated-marker", (["atwice"], ["stwice"]))

    page.set_content(
        PAGE
        + "<main><div>"
        + row(1)
        + "</div><div>"
        + row(1, "last")
        + "</div></main>"
        + row(1, "outside")
    )
    compare("last", (["alast"], ["slast"]), targets(1, "main > div:last-child .row"))
    page.set_content(
        PAGE + '<span id="title" hidden>Amount</span><article class="row">'
        '<strong hidden>Item 1</strong><input id="x" aria-labelledby="title">'
        '<button id="y" aria-label="Save">Other</button></article>' + row(11)
    )
    compare("accessible", (["x"], ["y"]))
    page.set_content(
        PAGE + '<article class="row"><strong>Item 1</strong>'
        '<input id="bad" aria-label="Amount extra"><button>Save all</button></article>' + row(10)
    )
    compare("wrong-name", ([], []))

    def shadow(html):
        page.evaluate(
            """html => document.querySelector('aside').attachShadow({mode:'open'}).innerHTML=html""",
            html,
        )

    page.set_content(PAGE + "<aside></aside>" + row(1) + SCRIPT)
    shadow(row(1, "root"))
    compare("shadow-order", (["aroot", "a1"], ["sroot", "s1"]))
    no_action(save)
    no_action(amount)
    page.set_content(PAGE + '<article class="row"><aside></aside></article>' + row(10) + SCRIPT)
    shadow("<strong>Item 1</strong>" + fields("host"))
    compare("shadow-parent", (["ahost"], ["shost"]))
    engine.fill(amount, "25")
    engine.click(save)
    engine.expect_text(STATUS, "Saved shost")
    assert page.evaluate("window.actions") == [["input", "ahost", True], ["click", "shost", True]]
    for target in (
        replace(amount, nth=0),
        replace(save, within=replace(save.within, nth=0)),
        replace(amount, within=Target("css", "article")),
        replace(save, within=replace(save.within, within=Target("css", "main"))),
        replace(amount, within=Target("css", '.row:has(strong:text-is("Item 1")) div')),
    ):
        assert engine.plan(target) is None
    page.set_content(PAGE + "<iframe></iframe>")
    with engine.frame(Target("css", "iframe")):
        assert engine.plan(save) is None
    engine._tracing = True
    try:
        assert engine.plan(amount) is None
    finally:
        engine._tracing = False
    print("controls", results, flush=True)
    return results


def parts(engine, target, arm):
    """Instrument the owner and child in one synchronous, unique synthetic read."""
    page = engine._require_page()
    owner = engine._locate(target.within)
    if arm:
        row_css, marker, _ = outcome_snapshot._LIST.fullmatch(target.within.value).groups()
        owner = outcome_snapshot._rows(page, row_css, marker)
    child = engine._locate(replace(target, within=None))
    timed = owner.locator("row_clock=parent").locator(child).locator("row_clock=child")
    query = page.locator("row_clock=begin").or_(timed)
    page.evaluate("performance.clearMarks()")
    for _ in range(READS):
        assert query.count() == 1
    marks = page.evaluate("performance.getEntriesByType('mark').map(e=>[e.name,e.startTime])")
    assert [k for k, _ in marks] == ["begin", "parent", "child"] * READS
    parent = sum(marks[i + 1][1] - marks[i][1] for i in range(0, len(marks), 3))
    total = sum(marks[i + 2][1] - marks[i][1] for i in range(0, len(marks), 3))
    return dict(parent_ms=parent, child_ms=total - parent)


def measure(engine, writer, store, n, pair, arm, body):
    engine.optimized = bool(arm)
    page = engine._require_page()
    page.set_content(body)
    pos = n // 2 + pair % 3 - 1
    amount, save = targets(pos)
    page.locator(f"#s{pos}").scroll_into_view_if_needed()
    result = {}
    for field in (amount, save):
        sample = parts(engine, field, arm)
        start = perf_counter_ns()
        for _ in range(READS):
            locator = engine.plan(field) if arm else engine._locate(field)
            assert locator.count() == 1
        sample["count_ms"] = (perf_counter_ns() - start) / 1e6
        result[field.kind] = sample
    name = f"{n}:{pair}:{arm}"
    actions = Actions(engine, writer, name, store)
    engine.redirects = 0
    start = perf_counter_ns()
    actions.fill(amount, "25", intent="Amount")
    filled = perf_counter_ns()
    actions.click(save, intent="Save")
    clicked = perf_counter_ns()
    actions.expect_text(
        STATUS, f"Saved s{pos}", intent="Receipt", assertion_id="saved", claim_id="row"
    )
    end = perf_counter_ns()
    assert engine.redirects == 2 * arm
    assert page.evaluate("window.actions") == [
        ["input", f"a{pos}", True],
        ["click", f"s{pos}", True],
    ]
    assert store.get(name, "Amount")["text"] == ""
    assert store.get(name, "Amount")["id"] == f"a{pos}"
    assert store.get(name, "Save")["id"] == f"s{pos}"
    result.update(
        fill_ms=(filled - start) / 1e6,
        click_ms=(clicked - filled) / 1e6,
        flow_ms=(end - start) / 1e6,
    )
    return result


def verify(root):
    data = json.loads((root / "samples.json").read_bytes())
    assert data["controls"]["reverse-operands"] != data["controls"]["nested"][1]
    events = [json.loads(e) for e in (root / "steps/run.jsonl").read_bytes().splitlines()]
    store = FingerprintStore(root / "memory.json", worker="")
    names = {f"{n}:{i}:{arm}" for n in SIZES for i in range(-1, PAIRS) for arm in (0, 1)}
    assert {e["test"] for e in events} == names
    for name in names:
        group = [e for e in events if e["test"] == name]
        (assertion,) = [e for e in group if e["kind"] == "assertion"]
        assert assertion["claim_id"] == "row" and assertion["assertion_id"] == "saved"
        assert assertion["outcome"] == "passed" and list(ui_steps(group)) == ["saved"]
        steps = [e for e in group if e["kind"] == "step.end"]
        assert [s["operation"]["method"] for s in steps] == ["fill", "click", "expect_text"]
        assert all(s["status"] == "ok" and not s.get("weakenings") for s in steps)
        assert steps[0]["fingerprint"]["text"] == ""
        for step, intent in zip(steps, ("Amount", "Save", "Receipt"), strict=True):
            assert step["fingerprint"] == store.get(name, intent)
    print("verified", len(names))
    return data


def report(*roots):
    results = [verify(root) for root in roots]
    assert all(r["controls"] == results[0]["controls"] for r in results)
    for n in SIZES:
        pairs = [p for data in results for p in data["sizes"][str(n)]]
        assert len(pairs) == PAIRS * len(results)
        for key in ("label", "role", "fill_ms", "click_ms", "flow_ms"):
            count = key in ("label", "role")
            a, b = zip(
                *(
                    [x[key]["count_ms"] / READS if count else x[key] for x in pair]
                    for pair in pairs
                ),
                strict=True,
            )
            print(
                n,
                key,
                round(median(a), 3),
                round(median(b), 3),
                round(100 * (1 - sum(b) / sum(a)), 2),
                sum(x > y for x, y in zip(a, b, strict=True)),
                "saved_ms",
                round((sum(a) - sum(b)) / len(a), 2),
                "paired_pct",
                round(median(100 * (1 - y / x) for x, y in zip(a, b, strict=True)), 2),
            )
            if count:
                for arm in (0, 1):
                    parent, child = [
                        sum(pair[arm][key][k] for pair in pairs) for k in ("parent_ms", "child_ms")
                    ]
                    print(
                        "  parts",
                        arm,
                        round(parent / (READS * len(pairs)), 3),
                        round(child / (READS * len(pairs)), 3),
                        round(100 * child / (parent + child), 2),
                    )


def run(root, reverse):
    root.mkdir()
    assert version("playwright") == "1.62.0"
    engine = Engine(headed=False, debug_port=0, browser_channel="chromium", timeout_ms=2500)
    store = FingerprintStore(root / "memory.json", worker="")
    try:
        engine.start()
        engine._pw.selectors.register("row_clock", CLOCK, content_script=True)
        print("Chromium", engine._browser.version, flush=True)
        data = dict(reverse=reverse, controls=controls(engine), sizes={})
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
            for n in reversed(SIZES) if reverse else SIZES:
                body = PAGE + "".join(row(i) for i in range(n)) + SCRIPT
                pairs = []
                for i in range(-1, PAIRS):
                    pair = [None, None]
                    first = (i + reverse) % 2
                    for arm in (first, 1 - first):
                        pair[arm] = measure(engine, w, store, n, i, arm, body)
                    if i >= 0:
                        pairs.append(pair)
                data["sizes"][n] = pairs
                print("measured", n, flush=True)
        store.flush()
        (root / "samples.json").write_text(json.dumps(data), encoding="utf-8")
    finally:
        engine.stop()
    report(root)


if __name__ == "__main__":
    if not __debug__ or sys.argv[2:] not in ([], ["--reverse"]):
        raise RuntimeError(
            "Enable assertions and supply an output directory with optional --reverse"
        )
    run(Path(sys.argv[1]), bool(sys.argv[2:]))
