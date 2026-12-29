"""S8-119 experiment. One scoped Chromium snapshot vs separate reads."""

from __future__ import annotations

import json
import math
import re
import sys
import time
from statistics import median

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect

from testence.engine import Target
from testence.engine.outcome_snapshot import snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import visible_only
from testence.engine.rendered_text import rendered_text

LABEL = "Запросить подтверждение"
STATUS = "Доступна"
ROW = '[data-testid="reward"]'
STATUS_CSS = ROW + " .state"
BUTTON = ROW + " button"
IDS = ("row", "status.node", "button.node", "status.text", "button.text", "button.enabled")
SETUP = """mode => {
    window.generation = (window.generation || 0) + 1
    const start = performance.now()
    window.samples = {visibility:document.visibilityState,frames:[],replaced:null}
    const generation = window.generation
    document.body.innerHTML = '<article data-testid="reward"><span class="state">Доступна</span><button>Запросить подтверждение</button></article>'
    const row = document.querySelector("article"), s=row.firstChild, b=row.lastChild
    if(mode === "duplicate") { const copy=row.cloneNode(true); copy.hidden=true; row.after(copy) }
    if(mode === "duplicate-status") { const copy=s.cloneNode(true); copy.hidden=true; s.after(copy) }
    if(mode === "temporary") { const copy=row.cloneNode(true); copy.hidden=true; row.after(copy)
        setTimeout(()=>copy.remove(),130) }
    if(mode === "ambiguous") { const copy=b.cloneNode(true); copy.disabled=true; b.after(copy) }
    if(mode === "neighbor") { const copy=row.cloneNode(true); copy.removeAttribute("data-testid"); row.after(copy); b.disabled=true }
    if(mode === "spent") s.textContent="Погашена"
    if(mode === "label") b.textContent="Отменить"
    if(mode === "invisible") b.style.opacity="0"
    if(mode === "hidden") s.hidden=true
    if(mode === "aria") b.setAttribute("aria-disabled","true")
    if(mode === "aria-name") b.setAttribute("aria-label","Отменить")
    if(mode === "aria-hidden") row.setAttribute("aria-hidden","true")
    if(mode === "opacity") row.style.opacity="0"
    if(mode === "unrelated") { const copy=row.cloneNode(true); copy.removeAttribute("data-testid"); row.after(copy); b.remove() }
    if(mode === "stale") {const copy=row.cloneNode(true); copy.removeAttribute("data-testid"); row.after(copy); s.remove()}
    if(mode === "empty") row.remove()
    if(mode === "fieldset") {const f=document.createElement("fieldset"); f.disabled=true; row.append(f); f.append(b)}
    if(mode === "fragment") s.innerHTML="<span style='opacity:0'>Доступна</span>"
    if(["disabled","split","alternate","replace","timer"].includes(mode)) b.disabled=true
    function replace(){
        const fresh=row.cloneNode(true)
        fresh.lastChild.disabled=false
        row.replaceWith(fresh)
        window.samples.replaced=performance.now()-start
    }
    if(mode === "timer") setTimeout(()=>{if(window.generation===generation) replace()},100)
    let frames=0
    function step(){
        if(window.generation !== generation) return
        frames++
        if(frames<=12) window.samples.frames.push(performance.now()-start)
        if(mode==="replace" && frames===6) {
            replace()
            return
        }
        if(mode==="alternate"){
            b.disabled=frames%2===0
            s.textContent=b.disabled ? "Доступна" : "Погашена"
        }
        requestAnimationFrame(step)
    }
    if(mode==="replace" || mode==="alternate") requestAnimationFrame(step)
}"""
SPLIT = """() => new Promise(done=>requestAnimationFrame(()=>{
    document.querySelector(".state").textContent="Погашена"
    document.querySelector("button").disabled=false
    done()
}))"""


def separate(engine, split=False):
    engine.expect_count(Target("css", ROW), 1)
    engine.expect_unique_text(Target("css", STATUS_CSS), STATUS)
    engine.expect_unique_text(Target("css", BUTTON), LABEL)
    if split:
        engine.native_page().evaluate(SPLIT)
    engine.expect_enabled(Target("css", BUTTON))
    return True


def native(page, locators, deadline, marker):
    # Reuse the isolated Testence marker, with Playwright's built-in retry loop.
    scan = page.locator("testence_scan=start")
    strict = "--strict" in sys.argv
    for i, loc in enumerate(locators):
        if strict and i < 3:
            # Derived matches are subsets of the three raw addresses.
            scan = scan.or_(loc.nth(1).locator(f"row_unique={i}"))
            if i:
                continue
        elif not strict:
            scan = scan.or_(loc.nth(1).locator(f"testence_scan=d{i}"))
        scan = scan.or_(visible_only(loc).first.locator(f"testence_scan=v{i}"))
    scan = scan.or_(page.locator("testence_scan=end"))
    required = ",".join(f"v{i}" for i in ((0, 3, 4, 5) if strict else range(len(IDS))))
    if marker:
        scan = scan.locator(f"row_ready={required}")
    remaining = math.ceil((deadline - time.monotonic()) * 1000)
    if remaining <= 0:
        return False, 0
    try:
        if marker:
            flags = scan.get_attribute("data-scan", timeout=remaining)
            if flags != required:
                raise RuntimeError("inconsistent row marker")
        else:
            expect(scan).to_have_attribute("data-scan", required, timeout=remaining)
    except PlaywrightTimeoutError:
        return False, 1
    except PlaywrightError as err:
        if not strict or "duplicate row address" not in str(err):
            raise
        return False, 1
    except AssertionError as err:
        if strict and "duplicate row address" in str(err):
            return False, 1
        if (
            "to_have_attribute" not in str(err)
            or "timeout" not in str(err)
            or not re.search(r"(?m)^Actual value: [dv0-9,]* *$", str(err))
        ):
            raise
        return False, 1
    return time.monotonic() <= deadline, 1


def combined(page, budget_ms, *, marker="--marker" in sys.argv):
    deadline = time.monotonic() + budget_ms / 1000
    row = page.get_by_test_id("reward")
    status = row.locator(".state")
    button = row.locator("button")

    def exact(element, value):
        matcher = re.compile(rf"^\s*{re.escape(value)}\s*$")
        return element.filter(has_text=matcher).locator(rendered_text(value, True))

    locators = [
        row,
        status,
        button,
        exact(status, STATUS),
        exact(button, LABEL),
        button.and_(page.get_by_role("button", name=LABEL, exact=True, disabled=False)),
    ]
    if "--native" in sys.argv or "--strict" in sys.argv:
        return native(page, locators, deadline, marker)
    reads = 0
    while True:
        reads += 1
        try:
            visible, duplicate = snapshot(page, locators, budget_ms, deadline)
        except PlaywrightTimeoutError:
            return False, reads
        if duplicate is not None or time.monotonic() > deadline:
            return False, reads
        if visible == list(range(len(IDS))):
            return True, reads
        # The experiment polls only a synthetic non-navigating page.
        if deadline - time.monotonic() < 0.018:
            return False, reads
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(done))")


def main():
    engine = PlaywrightCdpEngine(
        "http://127.0.0.1:15158", headed=False, browser_channel="chromium", timeout_ms=900
    )
    engine.start()
    try:
        page = engine.native_page()
        if "--marker" in sys.argv:
            assert "--strict" in sys.argv
            engine._pw.selectors.register(
                "row_ready",
                """(() => {
                    function query(root, flags) {
                        return root.getAttribute('data-scan') === flags ? root : null
                    }
                    return {query,queryAll(root, flags){return query(root, flags) ? [root] : []}}
                })()""",
                content_script=True,
            )
        if "--strict" in sys.argv:
            engine._pw.selectors.register(
                "row_unique",
                """(() => {
                    function reject(root, index) { throw new Error("duplicate row address " + index) }
                    return {query:reject,queryAll:reject}
                })()""",
                content_script=True,
            )
        page.set_content("<body></body>")
        page.evaluate(SETUP, "split")
        assert separate(engine, split=True)
        assert not combined(page, 250)[0]
        extra = (
            ("temporary", "aria-name", "aria-hidden", "opacity", "unrelated", "stale", "empty")
            if "--strict" in sys.argv
            else ()
        )
        failed = []
        for mode in (
            *extra,
            "duplicate-status",
            "ready",
            "replace",
            "timer",
            "alternate",
            "neighbor",
            "duplicate",
            "ambiguous",
            "spent",
            "label",
            "invisible",
            "hidden",
            "aria",
            "fieldset",
            "disabled",
            "fragment",
        ):
            page.evaluate(SETUP, mode)
            t = time.perf_counter()
            result, reads = combined(page, 500 if mode in {"replace", "timer"} else 230)
            elapsed = round(1000 * (time.perf_counter() - t), 2)
            samples = (
                page.evaluate("()=>window.samples")
                if mode in {"replace", "timer", "alternate"}
                else None
            )
            print(
                json.dumps(
                    {
                        "mode": mode,
                        "accepted": result,
                        "attempts_from_python": reads,
                        "ms": elapsed,
                        "samples": samples,
                    }
                )
            )
            if result != (mode in {"ready", "replace", "timer"}):
                failed.append(mode)
        page.evaluate(SETUP, "ready")
        compare = "--compare" in sys.argv
        if compare and not {"--strict", "--marker"}.issubset(sys.argv):
            raise ValueError("--compare requires both --strict and --marker")
        times = {"expect" if compare else "separate": [], "combined": []}
        for i in range(90):
            for name in list(times) if i % 2 else reversed(times):
                t = time.perf_counter_ns()
                if name == "combined":
                    assert combined(page, 900) == (True, 1)
                elif name == "expect":
                    assert combined(page, 900, marker=False) == (True, 1)
                else:
                    assert separate(engine)
                duration = (time.perf_counter_ns() - t) / 1e6
                if i >= 10:
                    times[name].append(duration)
        print(json.dumps(times))
        for name, rows in times.items():
            print(
                name,
                len(rows),
                "median",
                median(rows),
                "p95",
                sorted(rows)[math.ceil(0.95 * len(rows)) - 1],
            )
        assert not failed, failed
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
