"""Separate normal dialog closure from a failing diagnostic selector."""

import json
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import fingerprint_probe
import fingerprint_trace
from late_link import Actions, EvidenceWriter, PlaywrightCdpEngine, StepFailed, Target, ui_steps
from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

SAVE = Target("role", "button", name="Save", exact=True)
STATE = Target("testid", "state")
DIALOG = Target("css", "dialog[open]")
PAGE = """<!doctype html><meta charset="utf-8">
<dialog open><button id="submit">Save</button></dialog>
<output data-testid="state">Waiting</output>
<script>
const mode=new URLSearchParams(location.search).get("mode");
window.receipt={clicked:0,trusted:0,wrong:0,closed:0};
document.addEventListener("click",event=>{
  receipt.clicked++;
  receipt.trusted+=Number(event.isTrusted);
  receipt.wrong+=Number(event.target.id!=="submit");
  function finish(){
    document.querySelector("dialog").close();
    receipt.closed++;
    if(mode!=="broken") document.querySelector("output").textContent="Saved";
  }
  if(mode==="sync" || mode==="broken") finish();
  else setTimeout(finish,mode==="fault"?100:Number(mode));
});
</script>"""


def exercise(engine, writer, url, mode, index):
    case = f"{mode}-{index}"
    actions = Actions(engine, writer, case)
    actions.goto(f"{url}?mode={mode}")
    original = Locator.get_attribute
    faults = []

    def fail_read(locator, name, *args, **kwargs):
        if name == "data-scan":
            faults.append(1)
            raise PlaywrightTimeout("Synthetic failure inside diagnostic scan")
        return original(locator, name, *args, **kwargs)

    with patch.object(Locator, "get_attribute", fail_read) if mode == "fault" else nullcontext():
        actions.click(SAVE)
    assert len(faults) == int(mode == "fault")
    actions.expect_hidden(DIALOG)
    try:
        actions.expect_text(STATE, "Saved", claim_id="save", assertion_id="status")
    except StepFailed as exc:
        if mode != "broken" or not isinstance(exc.cause, AssertionError):
            raise
    else:
        assert mode != "broken"
    assert engine._require_page().evaluate("window.receipt") == dict(
        clicked=1, trusted=1, wrong=0, closed=1
    )
    return case


def series(folder, channel):
    folder.mkdir()
    path = folder / "index.html"
    path.write_text(PAGE, encoding="utf-8")
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, timeout_ms=1200, browser_channel=channel
    )
    modes = ("sync", 0, 4, 10, 75, "fault", "broken")
    items = {}
    try:
        engine.start()
        with fingerprint_probe.observe(folder), fingerprint_trace.observe(folder):
            with EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
                for i in range(6):
                    for mode in modes[i:] + modes[:i]:
                        name = exercise(engine, w, path.as_uri(), mode, i)
                        items[name] = mode
    finally:
        engine.stop()
    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    result = fingerprint_trace.verify(folder, events)
    timers = json.loads((folder / "fingerprints-cost.json").read_text(encoding="utf-8"))
    assert not timers["unmatched"]
    assert [r["seq"] for r in timers["rows"]] == list(result)
    counts = Counter()
    for name, mode in items.items():
        group = [e for e in events if e["test"] == name]
        assert list(ui_steps(group)) == ["status"]
        goto, click, hidden, visible = [e for e in group if e["kind"] == "step.end"]
        assert goto["status"] == click["status"] == hidden["status"] == "ok"
        assert (
            click["operation"]["method"] == "click" and click["operation"]["dispatch"] == "returned"
        )
        assert visible["status"] == ("fail" if mode == "broken" else "ok")
        (claim,) = [e for e in group if e["kind"] == "assertion"]
        assert (claim["claim_id"], claim["assertion_id"]) == ("save", "status")
        assert claim["outcome"] == ("failed" if mode == "broken" else "passed")
        assert click["seq"] < hidden["seq"] < claim["seq"]
        outcome = result[click["seq"]]
        if mode in ("sync", "broken"):
            assert outcome == "empty"
        elif mode == "fault":
            assert outcome == "raised"
        else:
            assert outcome in ("empty", "value")
        if outcome == "value":
            assert click["fingerprint"]["id"] == "submit"
        else:
            assert not click.get("fingerprint")
        counts[mode, outcome] += 1
    assert len(items) == 42
    print(channel, dict(counts))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    root.mkdir()
    for channel in ("chromium", "chromium-headless-shell"):
        series(root / channel, channel)
