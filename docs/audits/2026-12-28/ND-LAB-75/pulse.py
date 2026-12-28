"""Audit narrow text changes against real isolated-world samples after navigation."""

import json
import os
import random
import sys
import threading
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

import delays
from delays import TARGET, Handler, ThreadingHTTPServer, playwright_cdp

N = 12
BUDGET = 600


def page(size, case):
    start, width, mode = case.split("-")
    return (
        "<!doctype html>"
        + "<button>Dish</button>" * size
        + '<output data-testid="message">Waiting</output>'
        + f"""
        <script>
        window.done = new Promise(resolve => setTimeout(() => {{
            const el = document.querySelector("output");
            const mode = "{mode}";
            if (mode === "hidden") el.style.visibility = "hidden";
            el.textContent = mode === "missing" ? "Pending 2" : "Pending";
            const a = performance.now();
            const finish = () => {{
                el.textContent = "Ended";
                resolve([a, performance.now()]);
            }};
            if (mode === "dropped") finish();
            else setTimeout(finish, {int(width)});
        }}, {int(start)}));
        </script>"""
    )


def recording(source):
    changes = [
        ("let candidates;", "let candidates; const samples = [];"),
        (
            "if (token === 'start') {",
            """
        if (token === 'receipt') {
            const receipt = document.createElement('span');
            receipt.setAttribute('data-lab', JSON.stringify(samples));
            return [receipt];
        }
        if (token === 'start') {
            samples.push([performance.now()]);""",
        ),
        (
            "if (nodes.length !== 1) return nodes;",
            """
            if (nodes.length !== 1) {
                samples.at(-1).push(performance.now(), nodes.length);
                return nodes;
            }""",
        ),
        (
            "return query(nodes[0], token.slice(1)) ? nodes : [];",
            """
            const result = query(nodes[0], token.slice(1)) ? nodes : [];
            samples.at(-1).push(performance.now(), result.length);
            return result;""",
        ),
    ]
    for old, new in changes:
        assert source.count(old) == 1
        source = source.replace(old, new)
    return source


def observe(engine, size, case, arm):
    original = engine._wait_for_visibility

    def choose(*args, **kwargs):
        assert kwargs["first_text"] is True
        kwargs["first_text"] = bool(arm)
        return original(*args, **kwargs)

    path = f"/{size}/{case}/{len(Handler.urls)}"
    engine.reset_taps()
    engine.goto(path)
    engine.skip_render_probe()
    with patch.object(engine, "_wait_for_visibility", choose):
        start = time.perf_counter_ns()
        try:
            engine.expect_text(TARGET, "Pending", timeout_ms=BUDGET)
        except AssertionError as exc:
            assert isinstance(exc.__cause__, playwright_cdp.PlaywrightTimeoutError)
            ok = False
        else:
            ok = True
        elapsed = (time.perf_counter_ns() - start) / 1e6
    # All observations are read after the engine has committed to success/failure.
    tab = engine._require_page()
    a, b = tab.evaluate("() => window.done")
    assert tab.get_by_test_id("message").text_content() == "Ended"
    samples = json.loads(
        tab.locator("testence_rendered=receipt").get_attribute("data-lab", timeout=2000)
    )
    assert Handler.urls[-1] == path and samples and b >= a
    assert all(len(s) == 3 and s[0] <= s[1] and s[2] in (0, 1) for s in samples)
    hits = [s for s in samples if s[2]]
    assert all(a <= s[0] <= s[1] <= b for s in hits)
    if ok:
        assert hits and elapsed < BUDGET + 1
    assert engine.wait_ledger()[-1]["ok"] == ok
    mode = case.split("-")[-1]
    if mode == "stable":
        assert ok
    if mode in {"missing", "dropped", "hidden", "late"}:
        assert not ok and not hits
    return dict(ok=ok, start=a, end=b, hits=len(hits), elapsed=elapsed, samples=samples)


def collect(root, engine):
    controls = ["110-200-stable", "70-50-hidden", "70-50-missing", "75-0-dropped", "850-50-late"]
    sizes = [3, 1000]
    tasks = [(size, case) for size in sizes for case in controls]
    matrix = [(size, f"{delay}-9-short") for delay in [65, 145] for size in sizes]
    with (root / "samples.jsonl").open("x") as stream:
        for i in range(-1, N):
            random.Random(i + 215).shuffle(matrix)
            for size, case in tasks if i < 0 else matrix:
                for arm in [0, 1][:: (-1 if i % 2 else 1)]:
                    result = observe(engine, size, case, arm)
                    print(
                        json.dumps(dict(size=size, case=case, arm=arm, pair=i, **result)),
                        file=stream,
                        flush=True,
                    )
    data = list(map(json.loads, (root / "samples.jsonl").read_bytes().splitlines()))
    assert len(set(Handler.urls)) == len(data) == 2 * (len(tasks) + N * len(matrix))
    print("verified", len(data))
    for size, case in sorted(matrix):
        for arm in (0, 1):
            rows = [r for r in data if (r["size"], r["case"], r["arm"]) == (size, case, arm)]
            assert len(rows) == N
            spans = [r["end"] - r["start"] for r in rows]
            print(
                size,
                case,
                arm,
                sum(r["ok"] for r in rows),
                sum(r["hits"] > 0 for r in rows),
                sum(v < 20 for v in spans),
                *[round(f(spans), 2) for f in (min, median, max)],
            )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1])
    folder.mkdir()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        driver = playwright_cdp.PlaywrightCdpEngine(
            base_url=f"http://127.0.0.1:{server.server_port}",
            headed=False,
            debug_port=0,
            browser_channel="chromium-headless-shell",
        )
        driver.defer_render_probe = True
        with (
            patch.object(delays, "html", page),
            patch.object(playwright_cdp, "SELECTOR", recording(playwright_cdp.SELECTOR)),
        ):
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                driver.start()
                collect(folder, driver)
            finally:
                server.shutdown()
                thread.join()
                driver.stop()
