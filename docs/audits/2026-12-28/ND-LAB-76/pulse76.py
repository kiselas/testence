"""Check detection of short visible changes after a trusted Save click."""

import json
import os
import random
import sys
import threading
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

from sources import ARMS

N = 12
CONTROLS = ["110-250-stable", "70-50-hidden", "70-50-missing", "75-0-dropped", "850-50-late"]
SHORT = ["45-9-short", "75-9-short", "145-9-short"]


def page(size, case):
    start, width, mode = case.split("-")
    assert size == 0
    return f"""<!doctype html>
        <button>Save</button><output data-testid="message">Pending</output>
        <script>
        window.done = new Promise(resolve => {{
            const el = document.querySelector("output");
            document.querySelector("button").onclick = event => {{
                if (!event.isTrusted) return;
                const click = performance.now();
                setTimeout(() => {{
                    const mode = "{mode}";
                    if (mode === "hidden") el.style.visibility = "hidden";
                    el.textContent = mode === "missing" ? "Saved 2" : "Saved";
                    const a = performance.now();
                    const finish = () => {{
                        el.textContent = "Ended";
                        resolve([click, a, performance.now()]);
                    }};
                    if (mode === "dropped") finish();
                    else setTimeout(finish, {int(width)});
                }}, {int(start)});
            }};
        }});
        </script>"""


def observe(engine, case):
    path = f"/0/{case}/{len(delays.Handler.urls)}"
    engine.reset_taps()
    engine.goto(path)
    engine.skip_render_probe()
    engine.expect_text(delays.TARGET, "Pending")
    button = delays.Target("role", "button", name="Save")
    engine.click(button)
    assert engine.element_fingerprint(button)["text"] == "Save"
    begin = time.perf_counter_ns()
    try:
        engine.expect_text(delays.TARGET, "Saved", timeout_ms=pulse.BUDGET)
    except AssertionError as exc:
        assert isinstance(exc.__cause__, driver.PlaywrightTimeoutError)
        ok = False
    else:
        ok = True
    elapsed = (time.perf_counter_ns() - begin) / 1e6
    assert engine.wait_ledger()[-1]["ok"] == ok
    tab = engine._require_page()
    click, a, b = tab.evaluate("() => window.done")
    assert tab.get_by_test_id("message").text_content() == "Ended"
    samples = json.loads(
        tab.locator("testence_rendered=receipt").get_attribute("data-lab", timeout=2000)
    )
    assert delays.Handler.urls[-1] == path and click <= a <= b
    assert all(len(s) == 3 and s[0] <= s[1] and s[2] in (0, 1) for s in samples)
    assert any(s[1] < click and s[2] for s in samples)
    samples = [s for s in samples if s[0] >= click]
    assert samples
    hits = [s for s in samples if s[2]]
    assert all(a <= s[0] <= s[1] <= b for s in hits)
    if ok:
        assert hits and elapsed < pulse.BUDGET + 1
    if case in CONTROLS:
        assert ok == bool(hits) == case.endswith("-stable")
    return dict(
        case=case,
        ok=ok,
        click=click,
        start=a,
        end=b,
        hits=len(hits),
        elapsed=elapsed,
        samples=samples,
    )


def collect(folder, engine):
    tasks = list(CONTROLS)
    rng = random.Random(276)
    for _ in range(N):
        tasks.extend(rng.sample(SHORT, len(SHORT)))
    with (folder / "samples.jsonl").open("x") as stream:
        for case in tasks:
            print(json.dumps(observe(engine, case)), file=stream, flush=True)
    data = list(map(json.loads, (folder / "samples.jsonl").read_bytes().splitlines()))
    assert len(set(delays.Handler.urls)) == len(data) == len(tasks)
    print("verified", arm, len(data))
    for case in SHORT:
        rows = [r for r in data if r["case"] == case]
        assert len(rows) == N
        spans = [r["end"] - r["start"] for r in rows]
        print(
            arm,
            case,
            sum(r["ok"] for r in rows),
            sum(r["hits"] > 0 for r in rows),
            sum(s < 20 for s in spans),
            *[round(f(spans), 2) for f in (min, median, max)],
        )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    root, arm = Path(sys.argv[1]).resolve(), sys.argv[2]
    assert arm in (*ARMS, "dense")
    src = root / arm / "src"
    sys.path[:0] = [str(src), str(Path(__file__).resolve().parent.parent / "ND-LAB-75")]
    import delays
    import pulse

    driver = delays.playwright_cdp
    assert Path(driver.__file__).resolve().is_relative_to(src)
    folder = root / "pulses" / arm
    folder.mkdir(parents=True)
    with delays.ThreadingHTTPServer(("127.0.0.1", 0), delays.Handler) as server:
        browser = driver.PlaywrightCdpEngine(
            base_url=f"http://127.0.0.1:{server.server_port}",
            headed=False,
            debug_port=0,
            browser_channel="chromium-headless-shell",
        )
        browser.defer_render_probe = True
        with (
            patch.object(delays, "html", page),
            patch.object(driver, "SELECTOR", pulse.recording(driver.SELECTOR)),
        ):
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                browser.start()
                collect(folder, browser)
            finally:
                server.shutdown()
                thread.join()
                browser.stop()
