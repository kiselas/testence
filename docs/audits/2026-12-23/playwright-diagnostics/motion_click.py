"""Compare a single bounded animation read with the ordinary strict button click."""

import json
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from click_compare import receipts
from click_probe import observe
from late_link import Actions, EvidenceWriter, PlaywrightCdpEngine, StepFailed, Target, ui_steps
from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

SAVE = Target("role", "button", name="Save", exact=True)
STATE = Target("testid", "state")
BLOCKED = {
    "covered": "intercepts pointer events",
    "disabled": "not enabled",
    "moving": "not stable",
}
MODES = (0, 120, 350, 570, "opacity")
ORDER = tuple(permutations(("normal", "any", "transform")))
PAGE = """<!doctype html><meta charset="utf-8">
<style>button { width:100px;height:60px;margin:50px } output { display:block }</style>
<button id="save">Save</button><output data-testid="state">Waiting</output>
<script>
const mode=new URLSearchParams(location.search).get("mode");
const forever = mode === "moving";
const button=document.getElementById("save");
window.receipt={clicked:0,trusted:0,wrong:0,early:0,finished:0};
document.addEventListener("click",event=>{
  receipt.clicked++;
  receipt.trusted+=Number(event.isTrusted);
  receipt.wrong+=Number(event.target!==button);
  receipt.event=performance.now();
  receipt.early+=Number(!receipt.finished);
  button.className="after";
  if(mode==="remove") button.remove();
  if(event.target===button && mode!=="broken")
    document.querySelector("output").textContent="Saved";
});
if(mode==="disabled") button.disabled=true;
if(mode==="covered") {
  const block=document.createElement("aside");
  block.style="position:fixed;inset:0;z-index:2;background:#eee";
  document.body.append(block);
}
const ms=forever?500:Number(mode);
if(ms>0) {
  const animation=button.animate([{transform:"translateX(300px)"},{transform:"translateX(0px)"}],
      {duration:ms,iterations:forever?Infinity:1});
  animation.finished.then(()=>receipt.finished=performance.now());
} else {
  if(mode==="opacity")
    button.animate([{opacity:1},{opacity:0.9}],{duration:500,iterations:Infinity});
  receipt.finished=performance.now();
}
</script>"""
# Only a hint for this specific example. Never treat this read as a click or as an oracle.
IDLE = """strategy => {
  const buttons=document.querySelectorAll("button#save");
  if (buttons.length !== 1) throw Error("Unexpected save control");
  return !buttons[0].getAnimations().some(a=>
    (a.playState==="running" || a.pending) &&
    (strategy==="any" || (Number.isFinite(a.effect.getComputedTiming().endTime) &&
      a.effect.getKeyframes().some(frame=>"transform" in frame)))
  );
}"""


def exercise(engine, writer, url, mode, index, strategy):
    name = f"{index}-{mode}-{strategy}"
    read = strategy != "normal"
    ex = Actions(engine, writer, name)
    ex.goto(f"{url}?mode={mode}")
    blocked = mode in BLOCKED
    budget = 900 if blocked else 3000
    original = Locator.click
    remaining = []
    page = engine._require_page()

    def click(locator, **options):
        assert not remaining and options == {"force": False} and locator.page is page
        start = perf_counter_ns()
        left = budget
        if read:
            try:
                result = page.wait_for_function(
                    IDLE, arg=strategy, polling="raf", timeout=min(1000, budget // 2)
                )
                result.dispose()
            except PlaywrightTimeout:
                pass
            left = (budget * 1_000_000 - (perf_counter_ns() - start)) // 1_000_000
        assert left > 0
        remaining.append(left)
        return original(locator, timeout=left, **options)

    observed = []
    original_fingerprint = ex._fingerprint

    def fingerprint(*args, **kwargs):
        begin = perf_counter_ns()
        result = original_fingerprint(*args, **kwargs)
        observed.append((perf_counter_ns() - begin) / 1e6)
        return result

    with patch.object(Locator, "click", click), patch.object(ex, "_fingerprint", fingerprint):
        start = perf_counter_ns()
        try:
            ex.click(SAVE)
        except StepFailed as exc:
            assert blocked and isinstance(exc.cause, PlaywrightTimeout)
            assert BLOCKED[mode] in str(exc.cause)
        else:
            assert not blocked
        clicked = perf_counter_ns()
    try:
        ex.expect_text(
            STATE, "Waiting" if blocked else "Saved", claim_id="save", assertion_id="status"
        )
    except StepFailed as exc:
        assert mode == "broken" and isinstance(exc.cause, AssertionError)
    else:
        assert mode != "broken"
    end = perf_counter_ns()
    data = page.evaluate("window.receipt")
    assert len(remaining) == 1 and (remaining[0] < budget) == read
    assert data["clicked"] == data["trusted"] == int(not blocked)
    assert data["wrong"] == data["early"] == 0
    assert len(observed) == int(not blocked)
    return dict(
        case=name,
        mode=mode,
        strategy=strategy,
        index=index,
        remaining=remaining[0],
        diagnostic=observed[0] if observed else None,
        click=(clicked - start) / 1e6,
        total=(end - start) / 1e6,
        lag=None if blocked else data["event"] - data["finished"],
    )


def series(root, channel):
    root.mkdir()
    path = root / "index.html"
    path.write_text(PAGE, encoding="utf-8")
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, timeout_ms=1300, browser_channel=channel
    )
    rows = []
    with observe(root):
        try:
            engine.start()
            with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
                for i in range(-1, len(ORDER)):
                    offset = i % len(MODES)
                    modes = (
                        (*BLOCKED, "broken", "remove") if i < 0 else MODES[offset:] + MODES[:offset]
                    )
                    for mode in modes:
                        for strategy in ORDER[i]:
                            rows.append(exercise(engine, w, path.as_uri(), mode, i, strategy))
        finally:
            engine.stop()
    (root / "samples.json").write_text(json.dumps(rows), encoding="utf-8")
    events = [json.loads(line) for line in (root / "steps/run.jsonl").read_bytes().splitlines()]
    samples, steps = receipts(root, events)
    assert len(samples) == len(rows) == 3 * (5 + len(MODES) * len(ORDER))
    for row, (costs, marks), step in zip(rows, samples, steps, strict=True):
        assert row["case"] == step["test"]
        case = [e for e in events if e["test"] == row["case"]]
        assert list(ui_steps(case)) == ["status"]
        (bound,) = [e for e in case if e["kind"] == "assertion"]
        assert bound["claim_id"] == "save" and bound["assertion_id"] == "status"
        assert bound["outcome"] == ("failed" if row["mode"] == "broken" else "passed")
        assert step["seq"] < bound["seq"]
        assert marks["input"] == int(row["mode"] not in BLOCKED)
        if row["mode"] in BLOCKED:
            assert marks[row["mode"]] > 0
        if row["mode"] in BLOCKED or row["mode"] == "remove":
            assert step.get("fingerprint") is None
        else:
            assert step["fingerprint"]["classes"] == ["after"]
            assert step["fingerprint"]["id"] == "save"
        row["outside"] = step["duration_ms"] - costs.total() / 1e6
        if row["diagnostic"] is not None:
            assert row["outside"] + 0.051 >= row["diagnostic"]
        row["checks"] = marks["check"]
        row["point"] = costs["point"] / 1e6
        row["states"] = costs["states"] / 1e6
        row["retry"] = costs["retry"] / 1e6
    (root / "verified.json").write_text(json.dumps(rows), encoding="utf-8")
    success = [r for r in rows if r["index"] >= 0]
    print(
        channel,
        "measured",
        len(success),
        "diagnostic and outside engine, ms",
        *[round(sum(r[k] for r in success), 2) for k in ("diagnostic", "outside")],
    )
    for mode in MODES:
        arms = [[r for r in rows if r["mode"] == mode and r["strategy"] == v] for v in ORDER[0]]
        assert all([r["index"] for r in arm] == list(range(len(ORDER))) for arm in arms)
        print(
            channel,
            mode,
            "medians total lag checks point states retry",
            *[
                round(median(r[k] for r in arm), 2)
                for k in ("total", "lag", "checks", "point", "states", "retry")
                for arm in arms
            ],
            "sums",
            *[round(sum(r["total"] for r in arm), 2) for arm in arms],
            "wins",
            *[
                sum(x["total"] > y["total"] for x, y in zip(arms[0], b, strict=True))
                for b in arms[1:]
            ],
        )


def compare(first, second):
    assert first.resolve() != second.resolve()
    for channel in ("chromium", "chromium-headless-shell"):
        rows = []
        for root in (first, second):
            path = root / channel / "verified.json"
            batch = json.loads(path.read_text(encoding="utf-8"))
            assert len(batch) == len({row["case"] for row in batch}) == 105
            rows.extend(r for r in batch if r["index"] >= 0)
        assert len(rows) == 180
        diagnostic = sum(r["diagnostic"] for r in rows)
        outside = sum(r["outside"] for r in rows)
        print(
            channel, round(diagnostic, 2), round(outside, 2), round(100 * diagnostic / outside, 2)
        )
        for mode in MODES:
            arms = [[r for r in rows if r["strategy"] == s and r["mode"] == mode] for s in ORDER[0]]
            assert all([r["index"] for r in arm] == list(range(len(ORDER))) * 2 for arm in arms)
            normal, _, transform = arms
            print(
                mode,
                [round(median(r["total"] for r in arm), 2) for arm in arms],
                round(
                    100
                    * (1 - sum(r["total"] for r in transform) / sum(r["total"] for r in normal)),
                    2,
                ),
                sum(a["total"] > b["total"] for a, b in zip(normal, transform, strict=True)),
                [round(median(r["retry"] for r in arm), 2) for arm in arms],
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:2] == ["--compare"]:
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit(0)
    root = Path(sys.argv[1]).resolve()
    root.mkdir()
    for channel in ("chromium", "chromium-headless-shell"):
        series(root / channel, channel)
