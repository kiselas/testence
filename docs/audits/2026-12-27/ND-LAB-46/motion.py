"""Compare a trusted popup, first script, visible UI and actual visual profile."""

import json
import os
import sys
from pathlib import Path

from testence.engine import Target, playwright_cdp
from testence.visual import PROFILE_JS

HTML = """<!doctype html>
<script>window.initial = matchMedia("(prefers-reduced-motion: reduce)").matches</script>
<style>p {transition: opacity 2s}</style>
<p>Loading</p>
<button onclick="if (event.isTrusted) window.open('view.html')">Open</button>
<script>document.querySelector('p').textContent = initial ? "Reduced" : "Standard"</script>"""


def observe(browser):
    page = browser._require_page()
    page.wait_for_load_state("domcontentloaded")
    first = browser.evaluate("() => window.initial")
    assert type(first) is bool
    visible = browser.read_text(Target("css", "p"))
    diagnostic = browser.evaluate(PROFILE_JS)
    duration = browser.evaluate(
        "() => getComputedStyle(document.querySelector('p')).transitionDuration"
    )
    return dict(first=first, visible=visible, profile=diagnostic, duration=duration)


def sample(view, motion, device):
    engine = playwright_cdp.PlaywrightCdpEngine(
        headed=False,
        reduce_motion=motion,
        emulation={"device": "Pixel 5", "color_scheme": "dark"} if device else None,
    )
    try:
        engine.start()
        engine.goto(view.as_uri())
        main = observe(engine)
        engine.click_and_popup(Target("role", "button", name="Open"))
        assert engine.page_count() == 2
        popup = observe(engine)
        engine.switch_page(0)
        page = engine._require_page()
        page.emulate_media(media="print")
        assert engine.evaluate("() => matchMedia('print').matches")
        paper = observe(engine)
        page.emulate_media(media="null", reduced_motion="null")
        assert not engine.evaluate("() => matchMedia('print').matches")
        reset = observe(engine)
        engine.goto(view.as_uri())
        reload = observe(engine)
        return dict(main=main, popup=popup, paper=paper, reset=reset, reload=reload)
    finally:
        engine.stop()


def run(root, mode):
    base = root / mode
    assert (base / "src/testence/engine/playwright_cdp.py").samefile(playwright_cdp.__file__)
    view = base / "view.html"
    view.write_text(HTML, encoding="utf-8")
    results = {}
    for motion, device in ((False, False), (True, False), (True, True)):
        label = "device" if device else "enabled" if motion else "off"
        data = sample(view, motion, device)
        results[label] = data
        print(
            mode,
            label,
            [
                (
                    key,
                    row["first"],
                    row["visible"],
                    row["profile"]["reducedMotion"],
                    row["duration"],
                )
                for key, row in data.items()
            ],
            flush=True,
        )
    (base / "profile.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
