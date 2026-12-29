"""Exercise the clock against a separate page-side oracle and synthetic faults."""

from urllib.parse import quote

from dish_clock import FIELD, SEEDS, DishClock, split, tick
from playwright.sync_api import Error as PlaywrightError
from strict_collection import select

from testence.engine.playwright_cdp import PlaywrightCdpEngine

BASE = """<meta charset=utf-8><div class="view-options">
<span aria-live="polite">2 из 4</span></div><aside>4 из 4</aside>"""
SET = """([mode,delay]) => {
    const node = document.querySelector("span");
    window.truth = [];
    function mark(el) {
        const painted = el.getBoundingClientRect().width > 0;
        truth.push([performance.now(),painted]);
    }
    const change = () => {
        if (mode === "replace") {
            const next = node.cloneNode(false);
            next.textContent = "4 из 4";
            node.replaceWith(next);
            mark(next);
        } else if (mode === "duplicate") {
            node.textContent="4 из 4";
            const copy=node.cloneNode(true);
            copy.hidden=true;
            node.after(copy);
        } else if (mode === "hidden") {
            node.style.cssText="display:block;height:16px";
            node.innerHTML='<i hidden>4 из 4</i>';
        } else if (mode === "transparent") {
            node.style.opacity="0";
            node.textContent="4 из 4";
        } else if (mode !== "stale") {
            node.textContent="4 из 4";
            mark(node);
            if (mode === "pulse") setTimeout(()=>{
                node.textContent="2 из 4"; mark(node);
            },220);
        }
    };
    if (delay) setTimeout(change, delay);
    else change();
}"""


def reject(receipt):
    try:
        split(receipt)
    except AssertionError:
        return
    raise AssertionError("invalid result counted")


def controls(engine, page, arm):
    clock = DishClock(page, synthetic=True)
    try:
        for mode, delay in [
            ("ready", 0),
            ("late", 155),
            ("replace", 165),
            ("pulse", 2750),
            ("stale", 0),
            ("hidden", 0),
            ("transparent", 0),
            ("duplicate", 0),
        ]:
            previous = clock.world
            page.goto("data:text/html," + quote(BASE))
            assert clock.world != previous
            assert page.evaluate("typeof globalThis.dishRead") == "undefined"
            page.evaluate(SET, [mode, delay])
            if mode == "ready":
                # Set up a distinctly ready case outside the bracket's
                # uncertainty. Other cases start immediately.
                page.evaluate("() => new Promise(resolve => setTimeout(resolve, 30))")
            world = clock.world
            start = tick()
            status = "ok"
            try:
                engine.expect_text(FIELD, SEEDS[0], timeout_ms=delay + 350)
            except AssertionError:
                status = "missing"
            except PlaywrightError as exc:
                assert "strict mode violation" in str(exc)
                status = "duplicate"
            end = tick()
            data = clock.receipt(SEEDS[0], world, start, end)
            if mode in ("ready", "late", "replace", "pulse"):
                assert status == "ok"
                phase, wait, lag = split(data)
                assert phase == ("ready" if not delay else "delayed"), (phase, data)
                assert abs(wait + lag - (end - start)) < 1e-6
                if delay:
                    # Independent main-world timestamp, never supplied to
                    # the observer. The sample follows the DOM update.
                    truth, painted = page.evaluate("truth[0]")
                    marks = clock.evaluate("dishRead(0)")["marks"]
                    delta = marks[0][0] - truth
                    assert painted and 0 <= delta < 15
                if mode == "pulse":
                    page.wait_for_function("truth.length === 2")
                    expired = clock.receipt(SEEDS[0], world, start, tick())
                    assert [b for _, b in expired["marks"]] == [True, False]
                    reject(expired)
                    a, b = clock.evaluate("dishRead(0)")["marks"]
                    assert 200 <= b[0] - a[0] < 400
            else:
                assert status == ("duplicate" if mode == "duplicate" else "missing")
                assert data["marks"] == []
                reject(data)
            print(arm, mode, status, round(data["error"], 2), flush=True)
        try:
            clock.receipt(SEEDS[0], previous, start, tick())
        except AssertionError:
            pass
        else:
            raise AssertionError("stale world accepted")
    finally:
        clock.close()


def main():
    for marks in (
        [],
        [[100, True]],
        [[0, False]],
        [[-8, True], [1, False], [5, True]],
        [[1, True], [2, False]],
    ):
        reject(dict(marks=marks, elapsed=20, error=1))
    reject(dict(marks=[[-20, True]], elapsed=20, error=6))
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        for arm in ("two", "combined"):
            with select(arm):
                controls(engine, page, arm)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
