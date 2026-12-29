"""Probe delayed duplicates and permanent mismatches in the same recorded Actions path."""

import json
import tempfile
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from measure import FIELDS, HTML, bind, contract, stats
from remount import Pause, sample_for_mode

from testence.assurance import ui_steps
from testence.dsl.steps import StepFailed
from testence.engine import row
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

DAMAGE = """delay => {
    const b=document.querySelector('button')
    b.disabled=true
    if(!delay)return
    setTimeout(()=>{
        if(!b.isConnected)return
        const other=b.cloneNode(true)
        other.hidden=true
        b.after(other)
        setTimeout(()=>{other.remove();b.disabled=false},130)
    },delay)
}"""


def verify(path):
    events = []
    cases = 0
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if event["kind"] == "test.start":
                events = []
            events.append(event)
            if event["kind"] == "test.end":
                problems = {
                    e["assertion_id"]: e["actual"]["error"]
                    for e in events
                    if e["kind"] == "assertion" and e["outcome"] != "passed"
                }
                assert set(ui_steps(events)) == set(FIELDS)
                if event["test"].startswith("duplicate"):
                    assert problems == {"available": "ambiguous", "caption": "ambiguous"}
                else:
                    assert problems == {"available": "mismatch"}
                cases += 1
    return cases


def main():
    original = row.sample
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel="chromium", trace="on")
    engine.start()
    results = []
    try:
        page = engine.native_page()
        page.set_content(HTML)
        page.evaluate("""() => {
            window.turns=0
            window.work=setInterval(()=>{
                const t=performance.now()
                while(performance.now()-t<6) {}
                window.turns++
            },30)
        }""")
        plan = contract(True)
        meta = plan.ledger_context()
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            writer = EvidenceWriter(path, project_id="audit")
            try:
                for i, delay in enumerate([45, 80, 115, 150, 225, 370] * 4 + [0] * 5):
                    for mode in ["baseline", "burst"] if i % 2 else ["burst", "baseline"]:
                        label = "duplicate" if delay else "mismatch"
                        case = f"{label}-{mode}-{i}"
                        ex = bind(writer, case, engine, plan, meta)
                        pause = Pause(page, mode)

                        def sample(current, scan, positions, deadline, pause=pause, **kwargs):
                            assert current is pause.page
                            return sample_for_mode(
                                original, pause, scan, positions, deadline, **kwargs
                            )

                        with patch.object(row, "sample", sample):
                            page.evaluate("html=>document.body.innerHTML=html", HTML)
                            page.evaluate(DAMAGE, delay)
                            start = perf_counter_ns()
                            try:
                                ex.expect_together("offer", FIELDS, timeout_ms=1000)
                            except StepFailed:
                                elapsed = (perf_counter_ns() - start) / 1e6
                            else:
                                raise AssertionError("A defect went undetected")
                        writer.emit("test.end", test=case, status="failed")
                        writer.unbind_test(case)
                        results.append(
                            dict(
                                mode=mode,
                                label=label,
                                elapsed=elapsed,
                                pauses=pause.calls,
                                **pause.cost("ambiguous" if delay else "mismatch"),
                            )
                        )
            finally:
                writer.close()
            turns = page.evaluate("()=>{clearInterval(window.work);return window.turns}")
            saved = engine.finish_recording(failed=True, directory=path)
            assert turns and saved
            verified = verify(writer.path)
            assert verified == 58
            print(json.dumps(dict(turns=turns, verified=verified, results=results)))
        for mode in ("baseline", "burst"):
            for label in ("duplicate", "mismatch"):
                entries = [r for r in results if r["mode"] == mode and r["label"] == label]
                print(
                    mode,
                    label,
                    stats([r["elapsed"] for r in entries]),
                    stats([r["pauses"] for r in entries]),
                )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
