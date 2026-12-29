"""Cross-check nested timing with independent boundaries, errors and a real second browser."""

import json
import sys
from pathlib import Path
from time import perf_counter_ns

from path_clock import offsets
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect
from step_clock import event_totals, observe

from testence.dsl import Actions, StepFailed
from testence.engine import Target, playwright_cdp
from testence.evidence import EvidenceWriter


class Reader:
    def _query(self, broken):
        if broken:
            raise ValueError("synthetic read failure")
        return 7


def run(folder):
    folder.mkdir()
    engine = playwright_cdp.PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium-headless-shell", timeout_ms=400
    )
    try:
        engine.start()
        page = engine.native_page()
        with (
            observe(folder, Reader, detail=True),
            EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w,
        ):
            a = Actions(engine, w, "synthetic")
            assert Reader()._query(False) == 7
            with a.step("outer"):
                browser = page.context.browser
                assert browser is not None
                instance = browser.browser_type.launch(headless=True)
                try:
                    context = instance.new_context()
                    assert context.cookies() == []
                    context.route("**/*", lambda route: route.abort())
                    guest = context.new_page()
                    guest.set_content("<button onclick=\"this.textContent='Saved'\">Save</button>")
                    guest.get_by_role("button", name="Save", exact=True).click()
                    assert guest.get_by_role("button", name="Saved", exact=True).count() == 1
                    with guest.expect_event("console", timeout=1000) as pending:
                        guest.evaluate("console.log('saved')")
                    assert pending.value.text == "saved"
                    # A second access to this event is ready. A separate empty
                    # subscription must actually yield and propagate its timeout.
                    try:
                        with guest.expect_event("console", timeout=60):
                            pass
                    except PlaywrightTimeoutError:
                        pass
                    else:
                        raise AssertionError("an absent console event resolved")
                    expect(guest.get_by_role("button")).to_have_text("Saved")
                finally:
                    instance.close()
                with a.step("inner"):
                    page.set_content('<p id="state">Waiting</p>')
                    a.expect_text(
                        Target("css", "#state"), "Waiting", claim_id="start", assertion_id="ready"
                    )
                    assert Reader()._query(False) == 7
            t = perf_counter_ns()
            try:
                with a.step("failed outer"), a.step("failed inner"):
                    Reader()._query(True)
            except StepFailed as exc:
                assert isinstance(exc.cause, StepFailed) and isinstance(exc.cause.cause, ValueError)
            else:
                raise AssertionError("missing failure")
            failed = perf_counter_ns() - t
    finally:
        engine.stop()
    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    steps = [e for e in events if e["kind"] == "step.end"]
    assert [s["status"] for s in steps] == ["ok"] * 3 + ["fail"] * 2
    rows = json.loads((folder / "step-clock.json").read_bytes())
    edges = offsets(folder, events, rows)
    assert len(edges) == 10
    for event in events:
        if event["kind"] == "step.start":
            end = next(row for row in steps if row["step"] == event["step"])
            elapsed_ns = edges[end["seq"]] - edges[event["seq"]]
            assert abs(elapsed_ns / 1e6 - end["duration_ms"]) < 1
    for step, (seq, elapsed, own, costs) in zip(steps, rows, strict=True):
        assert seq == step["seq"] and 0 <= sum(c[1] for c in costs.values()) <= own <= elapsed
        assert abs(step["duration_ms"] - elapsed / 1e6) < 1
    assert len(rows) == 5
    for parent, child in ((2, 1), (1, 0), (4, 3)):
        assert rows[parent][1] - rows[child][1] == rows[parent][2]
    assert rows[-1][1] <= failed
    assert rows[3][3]["db"][2] == 1 and rows[1][3]["db"][2] == 0
    assert "db" not in rows[2][3]
    assert rows[2][3]["writer"][0] >= 2 and rows[2][3]["event"][0] == 3
    totals = event_totals(folder, rows)
    assert totals["ready"][0] >= 1 and totals["ready"][2] == 0
    assert totals["pending"][0] >= 1 and totals["pending"][2] == 1
    assert totals["unknown"] == [0, 0, 0]
    assert rows[2][3]["assertion"][0] == 1
    assert json.loads((folder / "outside-clock.json").read_bytes())["db"][0] == 1
    for key in ("launch", "context", "cookies", "page", "route", "close", "click", "count"):
        n, ns, errors = rows[2][3][key]
        assert n == 1 and ns > 0 and not errors
    print("verified two browsers, 5 steps, failed inner and outer", rows[2][3])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]))
