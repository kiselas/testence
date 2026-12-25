"""Interleaved control for the service page. Never reuse a test context or page."""

import json
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

URL = "http://127.0.0.1:15166/"
SOURCE = """<!doctype html><button>Record</button><output>Ready</output>
<script>
document.querySelector("button").onclick = () => {
    localStorage.setItem("state", "changed");
    document.cookie = "state=changed; Path=/";
    document.querySelector("output").textContent = "RESULT";
};
</script>"""
STATUS = Target("css", "output")
BUTTON = Target("css", "button")


class Worker(PlaywrightCdpEngine):
    def _configure_context(self):
        if self._shares_driver or not self.omit:
            super()._configure_context()


def check(session, broken):
    page = session._page
    assert page is not None and session._owns_context and session._shares_driver
    assert session._context.pages == [page] and not session._context.cookies()
    html = SOURCE.replace("RESULT", "Error" if broken else "Saved")

    def serve(route):
        if route.request.url == URL:
            route.fulfill(status=200, content_type="text/html", body=html)
        else:
            route.abort()

    session._context.route("**/*", serve)
    session.goto(URL)
    assert page.evaluate("!localStorage.length && !document.cookie")
    assert page.viewport_size == {"width": 980, "height": 720}
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    session.expect_text(STATUS, "Ready")
    session.click(BUTTON)
    try:
        session.expect_text(STATUS, "Saved", timeout_ms=300)
    except AssertionError:
        assert broken and page.locator("output").inner_text() == "Error"
    else:
        assert not broken
    assert page.evaluate("localStorage.state === 'changed' && document.cookie === 'state=changed'")
    assert [w["ok"] for w in session.wait_ledger() if w["op"] == "expect_text"] == [
        True,
        not broken,
    ]


def trial(omit):
    worker = Worker(headed=False, reduce_motion=True, viewport={"width": 980, "height": 720})
    worker.omit = omit
    start = perf_counter_ns()
    worker.start()
    ready = perf_counter_ns()
    sessions = []
    try:
        assert len(worker._context.pages) == int(not omit)
        for broken in (False, True, False):
            session = worker.sibling()
            created = perf_counter_ns()
            try:
                assert len(worker._browser.contexts) == 2
                assert session._context is not worker._context
                check(session, broken)
            finally:
                session.stop()
            assert worker._browser.contexts == [worker._context] and not worker._context.cookies()
            assert [w["ok"] for w in session.wait_ledger() if "close" in w["op"]] == [True]
            sessions.append((created, perf_counter_ns()))
    finally:
        worker.stop()
    end = perf_counter_ns()
    ledger = worker.wait_ledger()
    assert [w["op"] for w in ledger if w["op"] == "page.create"] == ["page.create"] * int(not omit)
    assert all(w["ok"] for w in ledger)
    assert [
        w["op"]
        for w in ledger
        if w["op"] in ("context.close", "browser.process_close", "driver.stop")
    ] == ["context.close", "browser.process_close", "driver.stop"]
    return {
        "start": ready - start,
        "first_context": sessions[0][0] - ready,
        "start_with_first": sessions[0][0] - start,
        "next_contexts": sum(b[0] - a[1] for a, b in zip(sessions, sessions[1:], strict=False)),
        "work": sum(done - opened for opened, done in sessions),
        "stop": end - sessions[-1][1],
        "total": end - start,
    }


def main(folder):
    folder.mkdir()
    pairs = []
    for i in range(10):
        row = {}
        for omit in (False, True) if i % 2 == 0 else (True, False):
            row["candidate" if omit else "base"] = trial(omit)
        pairs.append(row)
        with (folder / f"{i}.json").open("x", encoding="utf-8") as file:
            json.dump(row, file)
        print(i, *(round(row[k]["total"] / 1e6, 2) for k in ("base", "candidate")), flush=True)
    for key in pairs[0]["base"]:
        old, new = [[r[arm][key] / 1e6 for r in pairs] for arm in ("base", "candidate")]
        diff = [a - b for a, b in zip(old, new, strict=True)]
        print(
            key,
            *(round(statistics.median(xs), 2) for xs in (old, new, diff)),
            sum(d > 0 for d in diff),
            round(100 * sum(diff) / sum(old), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
