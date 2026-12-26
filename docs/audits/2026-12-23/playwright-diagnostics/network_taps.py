"""Replay local Playwright events through both tap implementations. No live target."""

import json
import subprocess
import sys
from statistics import median, quantiles
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace

from playwright.sync_api import expect, sync_playwright

from testence.engine.playwright_cdp import PlaywrightCdpEngine

BASE = "665b3092b3b57aa894a4f37074226d1fe8bbe927"
URL = "http://127.0.0.1:15166/"
HTML = """<!doctype html><button>Apply</button><output>Ready</output>
<script>
document.querySelector("button").onclick = async () => {
    const results = [];
    const calls = [["list","GET"],["create","POST"],["remove","DELETE"],["missing","GET"]];
    for (const [part, method] of calls) {
        const response = await fetch("/api/" + part, method !== "POST" ? {method} : {
            method, headers:{"Content-Type":"application/json"}, body:'{"name":"demo"}'
        });
        results.push([response.status, (await response.json()).id].join("/"));
    }
    document.querySelector("output").textContent = results.join(" ");
};
</script>"""


def prior_engine():
    path = "src/testence/engine/playwright_cdp.py"
    source = subprocess.check_output(["git", "show", f"{BASE}:{path}"])
    module = ModuleType("testence.engine._before_taps")
    module.__package__ = "testence.engine"
    sys.modules[module.__name__] = module
    exec(compile(source, path, "exec"), module.__dict__)
    return module.PlaywrightCdpEngine


def serve(route):
    url = route.request.url
    if url == URL:
        route.fulfill(status=200, content_type="text/html", body=HTML)
        return
    fixture = {
        URL + "api/list": (200, 1),
        URL + "api/create": (201, 2),
        URL + "api/remove": (202, 4),
        URL + "api/missing": (404, 3),
    }
    if url not in fixture:
        route.abort()
        return
    status, number = fixture[url]
    body = json.dumps({"id": number})
    route.fulfill(
        status=status,
        headers={
            "content-length": str(len(body)),
            "content-type": "application/json",
            "x-local": "control",
        },
        body=body,
    )


def collect(page):
    pairs = []

    def remember(response):
        if response.url.startswith(URL + "api/"):
            pairs.append((response.request, response))

    page.route("**/*", serve)
    page.on("response", remember)
    page.goto(URL)
    expect(page.locator("output")).to_have_text("Ready")
    page.get_by_role("button", name="Apply").click()
    expect(page.locator("output")).to_have_text("200/1 201/2 202/4 404/3")
    assert [(req.method, res.status) for req, res in pairs] == [
        ("GET", 200),
        ("POST", 201),
        ("DELETE", 202),
        ("GET", 404),
    ]
    return pairs


def trial(engine_type, pairs, bodies):
    engine = engine_type(capture_network_bodies=bodies)
    listeners = {}
    engine._attach_taps(SimpleNamespace(on=listeners.__setitem__))
    request, response = listeners["request"], listeners["response"]
    start = perf_counter_ns()
    for req, res in pairs:
        request(req)
        engine._mocked.add(req)  # all routes were fulfilled locally
        response(res)
    elapsed = (perf_counter_ns() - start) / 1e6
    records = engine.network_log()
    assert len(records) == len(pairs) and not engine._pending and not engine._mocked
    projection = []
    for (req, res), record in zip(pairs, records, strict=True):
        assert record.method == req.method and record.url == req.url
        assert record.status == res.status and record.duration_ms is not None
        assert record.mocked and not record.failure
        assert record.request_body == (
            '{"name":"demo"}' if bodies and req.method == "POST" else None
        )
        assert record.json_body() == (
            {201: {"id": 2}, 202: {"id": 4}, 404: {"id": 3}}.get(res.status) if bodies else None
        )
        projection.append((record.request_body, record.response_body))
    return elapsed, (projection, engine.browser_manifest()["capture"])


def measure(before, pairs, bodies):
    engines = [before, PlaywrightCdpEngine]
    times = [[], []]
    for index in range(22):
        results = [None, None]
        for side in (0, 1) if index % 2 == 0 else (1, 0):
            elapsed, results[side] = trial(engines[side], pairs, bodies)
            if index >= 2:
                times[side].append(elapsed)
        assert results[0] == results[1]
    print(
        json.dumps(
            {
                "exchanges": len(pairs),
                "bodies": bodies,
                "median_ms": [median(values) for values in times],
                "p95_ms": [quantiles(values, n=20, method="inclusive")[-1] for values in times],
                "wins": sum(a > b for a, b in zip(*times, strict=True)),
                "pairs_ms": list(zip(*times, strict=True)),
            }
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    before = prior_engine()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            events = collect(browser.new_page())
            # Same GET/mutation mix as one archive. A digest cannot give
            # every response status, so use successful GETs for this model.
            measure(before, [events[0]] * 662 + [events[1]] * 190 + [events[2]] * 14, False)
            measure(before, [events[0]] * 662, True)
            measure(before, events, True)
        finally:
            browser.close()
