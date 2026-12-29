"""Audit receipt times for a real drawer with an occupied second animation frame."""

import json
import sys
from pathlib import Path
from time import perf_counter_ns

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

FIXTURE = """<!doctype html><div id="drawer" style="width:160px;height:40px">Receipt</div>
<script>
const drawer=document.querySelector('#drawer');
const measure=drawer.getBoundingClientRect.bind(drawer);
window.reads=[];
drawer.getBoundingClientRect=function(){
    const t=performance.now();
    if (window.reads.length===1 && window.stall) {
        const deadline=t+320;
        while (performance.now()<deadline) {}
    }
    const box=measure();
    window.reads.push([t,performance.now(),box.width,box.height]);
    return box;
};
</script>"""


def run(path, require_fix):
    path.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    target = Target("css", "#drawer")
    budget = 220
    outcomes = []
    try:
        engine.start()
        page = engine.native_page()
        with EvidenceWriter(path, run_id="drawer", worker="", project_id="synthetic") as writer:
            for i, slow in enumerate((False, True, True, False)):
                name = f"case-{i}"
                page.goto("about:blank")
                page.set_content(FIXTURE)
                page.evaluate("(slow)=>window.stall=slow", slow)
                actions = Actions(engine, writer, name)
                start = perf_counter_ns()
                try:
                    actions.expect_settled(target, timeout_ms=budget)
                except StepFailed as exc:
                    assert isinstance(exc.cause, AssertionError)
                    outcome = "fail"
                else:
                    outcome = "ok"
                elapsed = (perf_counter_ns() - start) / 1e6
                ledger = engine.wait_ledger()[-1]
                early = page.evaluate("window.reads")
                page.wait_for_timeout(budget + 60)
                final = page.evaluate("window.reads")
                assert len(early) >= 2 and all(r[2:] == [160, 40] for r in final)
                assert ledger["op"] == "expect_settled" and ledger["ok"] is (outcome == "ok")
                assert (ledger["ms"] > budget) == slow
                assert (early[1][1] - early[1][0] >= 300) == slow
                print(name, slow, outcome, round(elapsed, 2), ledger["ms"], len(early), len(final))
                outcomes.append(outcome)
                if require_fix and not slow:
                    assert len(early) == len(final) == 2
        events = [
            json.loads(line)
            for line in (path / "drawer/run.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        steps = [e for e in events if e["kind"] == "step.end"]
        assert [(e["test"], e["step"], e["status"]) for e in steps] == [
            (f"case-{i}", "s1", outcome) for i, outcome in enumerate(outcomes)
        ]
        print("journal", [(e["status"], e["duration_ms"]) for e in steps])
        assert outcomes == (["ok", "fail", "fail", "ok"] if require_fix else ["ok"] * 4)
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sys.argv[2] in ("baseline", "fixed")
    run(Path(sys.argv[1]).resolve(), sys.argv[2] == "fixed")
