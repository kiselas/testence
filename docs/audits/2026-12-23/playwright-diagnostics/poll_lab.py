"""Private Chromium controls for S8-375. Use a fresh directory per run."""

import json
import sys
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from time import perf_counter_ns

from playwright.sync_api import Error as PlaywrightError
from poll_probe import observe
from poll_report import describe, join, load

from testence.assurance import ui_steps
from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

CASES = (
    ("ready", "<p>Ready</p>", "passed"),
    ("delayed", "<p>Old</p>", "passed"),
    ("hidden", "<p style='width:80px;height:20px'><span hidden>Ready</span></p>", "failed"),
    ("wrong", "<p>Ready 2</p>", "failed"),
    ("duplicate", "<p>Ready</p><p>Ready</p>", "inconclusive"),
)
WIRE = {"passed": "ok", "failed": "timeout", "inconclusive": "error"}


def corrupt(host, driver, folder, mode, expected):
    for fault in (
        "session",
        "step",
        "extra",
        "window",
        "outcome",
        "late",
        "polls",
        "budget",
        "omit",
        "backoff",
        "span",
        "clock",
        "end",
        "unmatched",
        "abort",
    ):
        h, d = deepcopy(host), deepcopy(driver)
        first = h["rows"][0]
        call = first[1][0]
        row = next(item for item in d["rows"] if item["id"] == call[1][0])
        if fault == "session":
            d["session"] += "0"
        elif fault == "step":
            first[0] += 1
        elif fault == "extra":
            d["rows"].append(row)
        elif fault == "window":
            call[0] += 1
        elif fault == "outcome":
            row["ok"] = not row["ok"]
        elif fault == "late":
            row["late"] += 1
        elif fault == "polls":
            row["polls"] = True
        elif fault == "budget":
            row["budget"] += 1
        elif fault == "omit":
            row["omit"] = False
        elif fault == "span":
            row["spans"].pop()
        elif fault == "clock":
            row["elapsedNs"] = call[2] + 1
        elif fault == "end":
            row["spans"][-1][1] = row["elapsedNs"] + 1
        elif fault == "unmatched":
            d["rows"].append(dict(row, id=max(r["id"] for r in d["rows"]) + 1))
        elif fault == "abort":
            row["abortNs"] = row["elapsedNs"] + 1
        else:
            row["backoff"].append(100)
        try:
            join(h, d, folder.name, mode, expected)
        except AssertionError:
            continue
        raise AssertionError(f"accepted damaged observation: {fault}")


def run(folder, mode):
    folder.mkdir()
    with observe(folder, mode) if mode != "plain" else nullcontext():
        engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1000)
        try:
            engine.start()
            page = engine.native_page()
            with EvidenceWriter(folder, run_id="poll", worker="", project_id="synthetic") as writer:
                actions = Actions(engine, writer, "poll")
                for name, body, outcome in CASES:
                    page.set_content("<!doctype html>" + body)
                    if name == "delayed":
                        page.evaluate(
                            "() => {setTimeout(() => document.querySelector('p').textContent = 'Ready', 70)}"
                        )
                    start = perf_counter_ns()
                    try:
                        actions.expect_text(
                            Target("css", "p"), "Ready", assertion_id=name, claim_id="state"
                        )
                    except StepFailed as exc:
                        if outcome == "inconclusive":
                            assert isinstance(
                                exc.cause, PlaywrightError
                            ) and "strict mode violation" in str(exc.cause)
                        elif outcome == "failed":
                            assert isinstance(
                                exc.cause, AssertionError
                            ) and "did not appear" in str(exc.cause)
                        else:
                            raise
                    else:
                        assert outcome == "passed"
                    print(mode, name, outcome, (perf_counter_ns() - start) / 1e6)
                    if outcome == "passed":
                        assert page.locator("p").inner_text() == "Ready"
            measured = [item for item in engine.wait_ledger() if item["op"] == "expect_text"]
            for (_, _, outcome), item in zip(CASES, measured, strict=True):
                assert item["ok"] is (outcome == "passed")
                assert ("text_probes" in item) is item["ok"]
        finally:
            engine.stop()

    # Direct Actions output, without a pytest run boundary.
    with (folder / "poll" / "run.jsonl").open(encoding="utf-8") as file:
        events = list(map(json.loads, file))
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    checks = [e for e in events if e["kind"] == "assertion"]
    ends = [e for e in events if e["kind"] == "step.end"]
    assert set(ui_steps(events)) == {name for name, _, _ in CASES}
    expected = {}
    for (name, _, outcome), check, end in zip(CASES, checks, ends, strict=True):
        assert (check["assertion_id"], check["claim_id"], check["outcome"]) == (
            name,
            "state",
            outcome,
        )
        assert end["step"] == check["step"]
        expected[end["seq"]] = WIRE[outcome]
    if mode == "plain":
        assert not any(folder.glob("poll-*.json"))
        return
    host, driver = load(folder / "poll-host.json"), load(folder / "poll-driver.json")
    rows = join(host, driver, folder.name, mode, expected)
    for (name, _, _), row, item, (_, calls) in zip(
        CASES, rows.values(), measured, host["rows"], strict=True
    ):
        if item["ok"]:
            timeouts, budget, elapsed_us = item["text_probes"]
            assert timeouts == row["errors"] == len(calls) - 1
            assert budget == sum(c[0] for c in calls[:-1])
            assert sum(c[2] for c in calls[:-1]) <= elapsed_us * 1000 + 500
            assert elapsed_us <= item["ms"] * 1000 + 51
        if name in ("hidden", "wrong"):
            assert row["polls"] > 1 and row["errors"] == row["calls"]
            if mode == "split":
                assert row["extra_polls_without_timer"] > 0
        describe(name, [row])
    corrupt(host, driver, folder, mode, expected)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    root.mkdir()
    for arm in ("plain", "split", "paced"):
        run(root / arm, arm)
