"""Run one sequential ABBA series against trusted clicks in Chromium."""

import json
import re
import sys
from pathlib import Path
from time import perf_counter_ns

from playwright.sync_api import Error as PlaywrightError
from poll_lab import WIRE
from poll_probe import observe
from poll_report import join, load
from pulse_report import ARMS, CASES, assess, compare

from testence.assurance import ui_steps
from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

PAGE = Path(__file__).with_name("pulse_page.js").read_text(encoding="utf-8")


def tick():
    return perf_counter_ns() / 1e6


def bracket(page):
    return [[tick(), page.evaluate("() => performance.now()"), tick()] for _ in range(3)]


def capture(page, actions, starts, case):
    name, kind, delay, frames = case
    page.set_content("<!doctype html><button>Show</button><section><p>Old</p></section>")
    page.evaluate(PAGE, dict(name=name, kind=kind, delay=delay, frames=frames))
    clocks = bracket(page)
    cursor = len(starts)
    actions.click(Target("css", "button"))
    before = tick()
    try:
        actions.expect_text(Target("css", "p"), "Ready", assertion_id=name, claim_id="state")
    except StepFailed as exc:
        if (
            isinstance(exc.cause, PlaywrightError)
            and "strict mode violation:" in str(exc.cause)
            and "resolved to 2 elements:" in str(exc.cause)
        ):
            outcome = "inconclusive"
        elif isinstance(exc.cause, AssertionError) and "did not appear" in str(exc.cause):
            outcome = "failed"
        else:
            raise
    else:
        outcome = "passed"
    # No extra Playwright reads between the click and the check. Wait for
    # fixture teardown even if the check finished on the very first frame.
    page.wait_for_function("() => !!window.pulse.final", timeout=3000).dispose()
    mark = page.evaluate("() => window.pulse")
    clocks += bracket(page)
    return dict(
        name=name, mark=mark, clocks=clocks, before=before, outcome=outcome, starts=starts[cursor:]
    )


def run(folder, mode):
    folder.mkdir()
    starts: list[tuple[list[int], int]] = []
    with observe(folder, mode, starts=starts) as session:
        run_id = f"{folder.name}-{session}"
        engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1000)
        try:
            engine.start()
            page = engine.native_page()
            with EvidenceWriter(folder, run_id=run_id, worker="", project_id="synthetic") as writer:
                actions = Actions(engine, writer, run_id)
                trials = [capture(page, actions, starts, case) for case in CASES]
        finally:
            engine.stop()
    with (folder / "pulses.json").open("x", encoding="utf-8") as file:
        json.dump(dict(run=run_id, trials=trials), file, allow_nan=False)


def report(folder, mode):
    receipt = load(folder / "pulses.json")
    host, driver = load(folder / "poll-host.json"), load(folder / "poll-driver.json")
    assert re.fullmatch("[a-f0-9]{32}", host["session"])
    run_id = f"{folder.name}-{host['session']}"
    assert receipt["run"] == run_id
    trials = receipt["trials"]
    with (folder / run_id / "run.jsonl").open(encoding="utf-8") as file:
        events = list(map(json.loads, file))
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert all(e["run_id"] == run_id for e in events)
    checks = [e for e in events if e["kind"] == "assertion"]
    ends = [e for e in events if e["kind"] == "step.end"]
    assert set(ui_steps(events)) == {case[0] for case in CASES}
    expected = {}
    for case, trial, check, click, end in zip(
        CASES, trials, checks, ends[::2], ends[1::2], strict=True
    ):
        assert click["operation"]["method"] == "click" and click["status"] == "ok"
        assert click["operation"]["dispatch"] == "returned"
        assert click["seq"] < check["seq"] < end["seq"]
        assert end["operation"]["method"] == "expect_text" and end["step"] == check["step"]
        assert check["oracle_kind"] == "ui" and check["claim_id"] == "state"
        assert check["expected"] == dict(target="css='p'", text="Ready", exact=True)
        assert check["expected"]["exact"] is True
        assert check["assertion_id"] == case[0] and check["outcome"] == trial["outcome"]
        if check["outcome"] == "passed":
            assert end["operation"]["dispatch"] == "returned" and end["status"] == "ok"
            assert check["actual"]["target"] == "css='p'" and check["actual"]["matched"] is True
        else:
            assert end["operation"]["dispatch"] == "raised" and end["status"] != "ok"
            error = check["actual"]["error"]
            if check["outcome"] == "inconclusive":
                assert "strict mode violation:" in error and "resolved to 2 elements:" in error
            else:
                assert "did not appear" in error
        expected[end["seq"]] = WIRE[trial["outcome"]]
    records = join(host, driver, folder.name, mode, expected)
    by_id = {row["id"]: row for row in driver["rows"]}
    rows = []
    previous = 0
    for case, trial, (seq, calls) in zip(CASES, trials, host["rows"], strict=True):
        assert trial["clocks"][0][0] >= previous
        previous = trial["clocks"][-1][-1]
        row = assess(case, trial, calls, by_id)
        rows.append(row)
        print(folder.name, row, "polls", records[seq]["polls"], flush=True)
    return mode, host["session"], rows


def main(root, *, replay=False):
    folders = [(root / f"pulse-{i}-{mode}", mode) for i, mode in enumerate(ARMS)]
    if not replay:
        root.mkdir()
        for folder, mode in folders:
            run(folder, mode)
    misses = compare([report(folder, mode) for folder, mode in folders])
    if misses:
        raise AssertionError(f"unobserved transient states: {misses}")


if __name__ == "__main__":
    if (
        not __debug__
        or len(sys.argv) not in (2, 3)
        or (len(sys.argv) == 3 and sys.argv[2] != "--replay")
    ):
        raise SystemExit("use pulse_lab.py DIRECTORY [--replay] with assertions enabled")
    main(Path(sys.argv[1]), replay=len(sys.argv) == 3)
