"""Isolated UI exercise. A new node after every click, one failed result and removal."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from fingerprint_compare import report, validate
from fingerprint_probe import observe
from late_link import Actions, EvidenceWriter, PlaywrightCdpEngine, StepFailed, Target, ui_steps

from testence.fingerprints import FingerprintStore

SAVE = Target("role", "button", name="Save", exact=True)
STATE = Target("testid", "state")
PAGE = """<!doctype html><meta charset="utf-8">
<button id="save-0">Save</button><output data-testid="state">Waiting</output>
<script>
window.stats = {count:0,trusted:0,wrong:0};
document.addEventListener("click", e=>{
  if(e.target.id!=="save-"+stats.count) stats.wrong++;
  stats.trusted+=Number(e.isTrusted);
  const number=++stats.count;
  if(number!==26) document.querySelector("output").textContent="Saved "+number;
  if(number===27){e.target.remove();return;}
  const next=e.target.cloneNode(true);
  next.id="save-"+number;
  e.target.replaceWith(next);
});
</script>"""


def exercise(engine, folder, watch):
    folder.mkdir()
    path = folder / "index.html"
    path.write_text(PAGE, encoding="utf-8")
    store = FingerprintStore(folder / "memory.json", worker="")
    elapsed = []
    with observe(folder) if watch else nullcontext():
        with EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
            for n in range(1, 28):
                case = f"click-{n}"
                actions = Actions(engine, w, case, store)
                if n == 1:
                    actions.goto(path.as_uri())
                start = perf_counter_ns()
                actions.click(SAVE, intent="Save")
                try:
                    actions.expect_text(STATE, f"Saved {n}", claim_id="save", assertion_id="status")
                except StepFailed as exc:
                    if n != 26 or not isinstance(exc.cause, AssertionError):
                        raise
                else:
                    assert n != 26
                duration = (perf_counter_ns() - start) / 1e6
                if 2 <= n <= 25:
                    elapsed.append(duration)
                assert engine._require_page().evaluate("window.stats") == dict(
                    count=n, trusted=n, wrong=0
                )
        store.flush()
    memory = FingerprintStore(folder / "memory.json", worker="")
    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    proofs = []
    for n in range(1, 28):
        name = f"click-{n}"
        case = [e for e in events if e["test"] == name]
        assert list(ui_steps(case)) == ["status"]
        (click,) = [
            e
            for e in case
            if e["kind"] == "step.end" and (e.get("operation") or {}).get("method") == "click"
        ]
        (bound,) = [e for e in case if e["kind"] == "assertion"]
        assert click["status"] == "ok" and click["seq"] < bound["seq"]
        assert (bound["claim_id"], bound["assertion_id"]) == ("save", "status")
        assert bound["outcome"] == ("failed" if n == 26 else "passed")
        fp = click.get("fingerprint")
        assert fp == memory.get(name, "Save")
        if n == 27:
            assert fp is None
        else:
            assert fp["id"] == f"save-{n}" and fp["text"] == "Save"
        proofs.append((fp, bound["outcome"]))
    if watch:
        data = json.loads((folder / "fingerprints-cost.json").read_text(encoding="utf-8"))
        assert data["unmatched"] == 0 and len(data["flushes"]) == 1 and data["flushes"][0][0]
        green = [e for e in events if e["kind"] == "step.end" and e["status"] == "ok"]
        targets = {
            (e["test"], e["step"]): bool(e.get("target"))
            for e in events
            if e["kind"] == "step.start"
        }
        assert len(green) == 54
        for row, event in zip(data["rows"], green, strict=True):
            validate(row, event, targets[event["test"], event["step"]])
        report(folder.name, data["rows"])
    (folder / "samples.json").write_text(json.dumps(elapsed), encoding="utf-8")
    return proofs, elapsed


def main(root):
    root.mkdir()
    for channel in ("chromium", "chromium-headless-shell"):
        engine = PlaywrightCdpEngine(
            headed=False, debug_port=0, timeout_ms=850, browser_channel=channel
        )
        try:
            engine.start()
            samples = {False: [], True: []}
            for i in range(4):
                observations = []
                for enabled in (bool(i % 2), not bool(i % 2)):
                    path = root / f"{channel}-{i}-{int(enabled)}"
                    signature, ms = exercise(engine, path, enabled)
                    observations.append(signature)
                    samples[enabled].extend(ms)
                assert observations[0] == observations[1]
            for enabled, ms in samples.items():
                assert len(ms) == 96
                print(channel, enabled, len(ms), round(sum(ms), 2), round(median(ms), 2))
        finally:
            engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
