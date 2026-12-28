"""Isolate late mounting of one strict link. Never alter installed Playwright."""

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from statistics import median
from unittest.mock import patch

from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.assurance import ui_steps
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

LINK = Target("css", 'a[href="#banquets"]')
STATE = Target("testid", "state")
DELAYS = (0, 60, 340, 570, 740, 920)
CONTROLS = ("absent", "duplicate", "covered", "disabled", "hidden", "broken")
HTML = """<!doctype html><meta charset="utf-8">
<style>body {font:20px sans-serif} output {display:block;margin:80px}</style>
<div id="menu"></div><output data-testid="state">Waiting</output>
<script>
const mode = new URLSearchParams(location.search).get("mode");
window.receipt = {mount:null, event:null, count:0, trusted:0};
function mount(){
  if(mode === "absent") return;
  const link = document.createElement('a');
  link.href = "#banquets";
  link.textContent = "Banquets";
  if(mode === "disabled") link.setAttribute("aria-disabled", "true");
  if(mode === "hidden") link.hidden = true;
  menu.append(link);
  if(mode === "duplicate") menu.append(link.cloneNode(true));
  if(mode === "covered"){
     const block = document.createElement("aside");
     block.style = "position:fixed;inset:0;background:#eee";
     document.body.append(block);
  }
  receipt.mount = performance.now();
}
document.addEventListener("click", e => {
  receipt.count++;
  receipt.event = performance.now();
  receipt.trusted += Number(e.isTrusted);
  if(e.target.matches('a[href="#banquets"]') && mode !== "broken")
    document.querySelector("output").textContent = "Banquets open";
});
if(Number(mode)) setTimeout(mount,Number(mode)); else mount();
</script>"""


def measure(engine, writer, page, url, mode, index, preflight, *, probe=None):
    case = f"{mode}-{index}-{int(preflight)}"
    actions = Actions(engine, writer, case)
    actions.goto(f"{url}?mode={mode}")
    blocked = mode in CONTROLS and mode != "broken"
    budget = 700 if blocked else 4000
    original = Locator.click
    calls = []
    observed = []

    def click(locator, **options):
        assert not options.get("force") and "timeout" not in options
        deadline = time.monotonic() + budget / 1000
        remaining = budget
        if preflight:
            # One read before the only real click. A probe timeout is not
            # an action failure. The action still has the remaining time.
            try:
                limit = min(2450, budget // 2)
                if probe is None:
                    locator.wait_for(state="attached", timeout=limit)
                else:
                    probe(locator, LINK.value, limit)
            except PlaywrightTimeout:
                pass
            remaining = math.floor((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                raise PlaywrightTimeout("no time for click")
        calls.append(remaining)
        return original(locator, timeout=remaining, **options)

    with patch.object(Locator, "click", click):
        start = time.perf_counter_ns()
        try:
            actions.click(LINK)
        except StepFailed as exc:
            if not blocked:
                raise
            if mode == "duplicate":
                assert "strict mode violation" in str(exc.cause)
            else:
                assert isinstance(exc.cause, PlaywrightTimeout)
                reason = {
                    "covered": "intercepts pointer events",
                    "disabled": "not enabled",
                    "hidden": "not visible",
                }
                if mode in reason:
                    assert reason[mode] in str(exc.cause)
            observed.append("click")
        else:
            assert not blocked
        elapsed = (time.perf_counter_ns() - start) / 1e6
    assert len(calls) == (0 if mode == "duplicate" and preflight else 1)
    assert all(0 < ms <= budget for ms in calls)
    try:
        actions.expect_text(
            STATE,
            "Waiting" if blocked else "Banquets open",
            claim_id="banquets",
            assertion_id="state",
        )
    except StepFailed as exc:
        if mode != "broken" or not isinstance(exc.cause, AssertionError):
            raise
        observed.append("result")
    total = (time.perf_counter_ns() - start) / 1e6
    assert observed == (["click"] if blocked else ["result"] if mode == "broken" else [])
    receipt = page.evaluate("window.receipt")
    assert receipt["count"] == receipt["trusted"] == int(not blocked)
    assert page.url.endswith("#banquets") == (not blocked)
    lag = None if blocked else receipt["event"] - receipt["mount"]
    return dict(
        case=case,
        mode=mode,
        index=index,
        preflight=preflight,
        click_ms=elapsed,
        total_ms=total,
        lag_ms=lag,
        budgets=calls,
        observed=observed,
    )


def validate(path, rows):
    groups = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        groups[event["test"]].append(event)
    assert len(groups) == len(rows)
    for row in rows:
        events = groups[row["case"]]
        steps = [e for e in events if e["kind"] == "step.end"]
        clicks = [e for e in steps if e.get("operation", {}).get("method") == "click"]
        result = [e for e in steps if e.get("operation", {}).get("method") == "expect_text"]
        assert len(clicks) == len(result) == 1
        assert clicks[0]["seq"] < result[0]["seq"]
        assert clicks[0]["status"] == ("fail" if "click" in row["observed"] else "ok")
        assert result[0]["status"] == ("fail" if "result" in row["observed"] else "ok")
        assert list(ui_steps(events)) == ["state"]
        (check,) = [e for e in events if e["kind"] == "assertion"]
        assert check["claim_id"] == "banquets" and check["assertion_id"] == "state"
        assert check["outcome"] == ("failed" if "result" in row["observed"] else "passed")


def run(root, pairs, reverse):
    root.mkdir(parents=True, exist_ok=False)
    path = root / "index.html"
    path.write_text(HTML, encoding="utf-8")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=4000)
    rows = []
    try:
        engine.start()
        page = engine._require_page()
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
            for i in range(-1, pairs):
                modes = (
                    CONTROLS if i == -1 else DELAYS[i % len(DELAYS) :] + DELAYS[: i % len(DELAYS)]
                )
                for mode in reversed(modes) if reverse else modes:
                    for side in ((i % 2) ^ reverse, (1 - i % 2) ^ reverse):
                        rows.append(
                            measure(engine, writer, page, path.as_uri(), mode, i, bool(side))
                        )
    finally:
        engine.stop()
    (root / "samples.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    validate(root / "steps/run.jsonl", rows)
    print("verified", len(rows), "controls", len(CONTROLS) * 2)
    for mode in DELAYS:
        a, b = [
            [r for r in rows if r["mode"] == mode and r["preflight"] == side]
            for side in (False, True)
        ]
        assert len(a) == len(b) == pairs
        diff = [y["total_ms"] - x["total_ms"] for x, y in zip(a, b, strict=True)]
        print(
            "delay",
            mode,
            "medians",
            *[
                round(median(r[k] for r in arm), 1)
                for k in ("total_ms", "lag_ms")
                for arm in (a, b)
            ],
            "delta",
            round(median(diff), 1),
            "sum",
            round(sum(diff), 1),
            "wins",
            sum(d < 0 for d in diff),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=6)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    assert args.pairs >= 1
    run(args.out.resolve(), args.pairs, args.reverse)
