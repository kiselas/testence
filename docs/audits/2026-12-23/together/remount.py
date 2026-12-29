"""Audit only. Try shorter polling and mutation wakeups on a trusted synthetic page."""

import argparse
import json
import random
import tempfile
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from measure import HTML, bind, contract, stats, trial, verify

from testence import timing_rows
from testence.engine import row
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

WAKE = """limit => new Promise(resolve => {
    const observer = new MutationObserver(done)
    const timer = setTimeout(done, limit)
    function done(){clearTimeout(timer);observer.disconnect();resolve(true)}
    observer.observe(document, {subtree:true, childList:true, attributes:true,characterData:true})
})"""
REPLACE = """delay => {
    window.ready=null
    const before=document.querySelector('article'), after=before.cloneNode(true)
    before.querySelector('button').disabled=true
    const t=performance.now()
    setTimeout(()=>{before.replaceWith(after);window.ready=performance.now()-t},delay)
}"""
MODES = ("baseline", "cap12", "wake")


def legacy_gap(misses):
    return min(40, 12 * 2 ** (misses - 1))


def sample_for_mode(original, pause, scan, positions, deadline, **kwargs):
    pause.record = kwargs["record"]
    if pause.mode == "burst":
        return original(pause, scan, positions, deadline, **kwargs)
    with patch.object(row, "_poll_gap", legacy_gap):
        return original(pause, scan, positions, deadline, **kwargs)


class Pause:
    def __init__(self, page, mode):
        self.page = page
        self.mode = mode
        self.calls = 0
        self.record = None

    def cost(self, condition):
        assert self.record and self.record["condition"] == condition
        readings = timing_rows.sample(self.record)
        assert readings
        cost = timing_rows.cost(self.record, readings)
        assert cost and cost[0] == self.calls
        _, timeouts, late, read_us, pause_us = cost
        return dict(
            samples=readings[0], timeouts=timeouts, late=late, read_us=read_us, pause_us=pause_us
        )

    def wait_for_timeout(self, ms):
        self.calls += 1
        if self.mode == "wake":
            self.page.evaluate(WAKE, ms)
        else:
            capped = self.mode == "cap12"
            self.page.wait_for_timeout(min(12, ms) if capped else ms)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--burst", action="store_true")
    parser.add_argument("--seed", type=int, default=224)
    args = parser.parse_args()
    modes = ("baseline", "cap12", "burst") if args.burst else MODES
    original = row.sample
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel="chromium", trace="on")
    engine.start()
    results = []
    rng = random.Random(args.seed)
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
                for i in range(-10, 120 if args.burst else 110):
                    delay = 0 if i < 0 or i >= 100 else rng.randint(55, 145)
                    if i >= 110:
                        delay = rng.randint(375, 525)
                    for mode in rng.sample(modes, len(modes)):
                        case = f"trial-{i + 10}-{mode}"
                        ex = bind(writer, case, engine, plan, meta)
                        pause = Pause(page, mode)

                        def sample(current, scan, positions, deadline, pause=pause, **kwargs):
                            assert current is pause.page
                            return sample_for_mode(
                                original, pause, scan, positions, deadline, **kwargs
                            )

                        with patch.object(row, "sample", sample):
                            if delay:
                                page.evaluate(REPLACE, delay)
                            elapsed = trial(ex, True)
                        actual = page.evaluate("()=>window.ready") if delay else 0
                        assert actual is not None
                        cost = pause.cost("matched")
                        writer.emit("test.end", test=case, status="passed")
                        writer.unbind_test(case)
                        if i >= 0:
                            results.append(
                                dict(
                                    mode=mode,
                                    delay=delay,
                                    elapsed=elapsed,
                                    lag=elapsed - actual,
                                    pauses=pause.calls,
                                    **cost,
                                )
                            )
            finally:
                writer.close()
            turns = page.evaluate("()=>{clearInterval(window.work);return window.turns}")
            saved = engine.finish_recording(failed=False, directory=path)
            assert turns and saved
            verified = verify(writer.path)
            assert verified == (390 if args.burst else 360)
            print(json.dumps(dict(turns=turns, verified=verified, results=results)))
        for mode in modes:
            delayed = [r for r in results if r["mode"] == mode and 0 < r["delay"] < 300]
            long = [r for r in results if r["mode"] == mode and r["delay"] > 300]
            if long:
                print(
                    mode,
                    "long",
                    stats([r["lag"] for r in long]),
                    "mean pauses",
                    mean(r["pauses"] for r in long),
                )
            ready = [r for r in results if r["mode"] == mode and not r["delay"]]
            assert all(not r["pauses"] for r in ready)
            print(
                mode,
                "lag",
                stats([r["lag"] for r in delayed]),
                "elapsed",
                stats([r["elapsed"] for r in delayed]),
                "mean pauses",
                mean(r["pauses"] for r in delayed),
                "ready",
                stats([r["elapsed"] for r in ready]),
            )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
