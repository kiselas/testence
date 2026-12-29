"""The heading clock must never attribute another page or an old heading to a wait."""

from urllib.parse import quote

from dish_clock import split, tick
from nd_heading import HeadingClock
from playwright.sync_api import Error as PlaywrightError

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def rejected(fn):
    try:
        fn()
    except AssertionError:
        return
    raise AssertionError("missing, stale or ambiguous heading accepted")


def doc(page, markup):
    page.goto("data:text/html," + quote('<meta charset="utf-8">' + markup))


def main():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        clock = HeadingClock(page, synthetic=True)
        title = clock.seeds[0]
        field = Target("role", "heading", name=title, exact=True)
        present = f"<h1>{title}</h1>"
        for markup in (
            "<h1>Old</h1>",
            f"<h1 hidden>{title}</h1>",
            f"<h1 aria-hidden=true>{title}</h1>",
            f'<h1 style="opacity:0">{title}</h1>',
            present + present,
            present + f"<h1 hidden>{title}</h1>",
        ):
            doc(page, markup)
            start = tick()
            assert clock.evaluate("dishRead(0)")["marks"] == []
            if markup == present + present:
                try:
                    engine.expect_visible(field, timeout_ms=250)
                except PlaywrightError as exc:
                    assert "strict mode violation" in str(exc)
                else:
                    raise AssertionError("two visible headings")
            rejected(lambda: split(clock.read(page, field, clock.world, start, tick())))
        doc(page, present)
        old = clock.world
        start = tick()
        engine.expect_visible(field)
        ready = clock.read(page, field, old, start, tick())
        assert ready["marks"][-1][1] and ready["metrics"]["dcl"] > 0
        doc(page, "<h1>Old</h1>")
        page.evaluate(
            """text=>setTimeout(()=>{
            const next=document.createElement("h1");
            next.textContent=text; document.querySelector("h1").replaceWith(next);
            window.truth=performance.now();
        },125)""",
            title,
        )
        world = clock.world
        before = tick()
        engine.expect_visible(field)
        end = tick()
        data = clock.read(page, field, world, before, end)
        assert split(data)[0] == "delayed"
        truth = page.evaluate("window.truth")
        delta = data["marks"][-1][0] - data["origin"] - truth
        assert 0 <= delta < 15
        rejected(lambda: clock.read(page, field, old, before, end))
        other = page.context.new_page()
        doc(other, present)
        rejected(lambda: clock.read(other, field, world, before, end))
        other.close()
        page.evaluate("document.querySelector('h1').remove()")
        rejected(lambda: split(clock.read(page, field, world, before, tick())))
        page.evaluate(
            """text=>{const el=document.createElement('h1');
            el.textContent=text; document.body.append(el)}""",
            title,
        )
        rejected(lambda: split(clock.read(page, field, world, before, tick())))
        # Navigate mid-wait to the same visible text. The new document
        # can satisfy a public wait but cannot inherit the old timestamp.
        start = tick()
        doc(page, present)
        engine.expect_visible(field)
        rejected(lambda: clock.read(page, field, world, start, tick()))
        guest = clock.seeds[1]
        top = f'<header class="restaurant-row"><h1 class="establishment-name">{guest}</h1></header>'
        doc(page, top + f"<h3 hidden>{guest}</h3>")
        data = clock.evaluate("dishRead(1)")
        assert data["marks"][-1][1] and data["metrics"]["all"] == 2
        assert data["metrics"]["titles"] == data["metrics"]["collapsed"] == 1
        page.evaluate("document.querySelector('h3').hidden=false")
        assert not clock.evaluate("dishRead(1)")["marks"][-1][1]
        doc(page, top + f"<h1 hidden>{guest}</h1>")
        assert not clock.evaluate("dishRead(1)")["marks"]
        doc(page, f"<h3>{guest}</h3>")
        assert not clock.evaluate("dishRead(1)")["marks"]
        doc(page, "<h1>Old</h1>")
        page.evaluate(
            """async text=>{
                // Start in an ordinary renderer task, outside the CDP evaluation.
                await new Promise(resolve=>setTimeout(resolve,30));
                document.querySelector("h1").textContent=text;
                await Promise.resolve();
                const end=performance.now()+85;
                while (performance.now()<end) {}
                await new Promise(resolve=>setTimeout(resolve,100));
            }""",
            title,
        )
        observed = clock.evaluate("dishRead(0)")["metrics"]
        if "thread" in observed:
            thread = observed["thread"]
            assert thread["supported"] and thread["overlap"] == 1, thread
            assert min(thread["remaining"], thread["timer"], thread["frame"]) >= 75, thread
            print("blocked renderer", thread)
        clock.close()
        print("heading controls passed", round(delta, 2))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
