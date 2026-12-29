"""Separate Chromium fetch/DOM timestamps from the wall time of native probes."""

import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import form as lab
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

MONITOR = b"""<script>
window.t={};
for(const name of ["input","click","submit"])
  document.addEventListener(name,()=>t[name]=performance.now(),true);
new MutationObserver(()=>t.result=performance.now()).observe(
  document.querySelector("#result"),{childList:true});
</script>"""
TIMES = """()=>{
    const r=performance.getEntriesByType("resource").filter(e=>e.initiatorType==="fetch");
    if (r.length !== 1) throw Error("expected a single fetch");
    const e=r[0];
    return {start:t.submit-t.click, prepare:e.startTime-t.submit,
        queue:e.requestStart-e.startTime, response:e.responseStart-e.requestStart,
        transfer:e.responseEnd-e.responseStart, render:t.result-e.responseEnd,
        dom:t.result-t.submit, age:performance.now()-t.result};
}"""


def measure(root):
    root.mkdir(exist_ok=False)
    store = FingerprintStore(root / "memory.json", worker="")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    engine.defer_render_probe = True
    markup = lab.form
    probe = engine._wait_for_node

    def track(locator, state, ms, *, text):
        start = perf_counter_ns()
        try:
            result = probe(locator, state, ms, text=text)
        except PlaywrightTimeout:
            probes.append([ms, "timeout", (perf_counter_ns() - start) / 1e6])
            raise
        probes.append([ms, "ok", (perf_counter_ns() - start) / 1e6])
        return result

    with (
        lab.site() as (cases, url),
        EvidenceWriter(root, run_id="forms", worker="", project_id="synthetic") as writer,
        patch.object(lab, "form", lambda *args: markup(*args) + MONITOR),
        patch.object(engine, "_wait_for_node", track),
        (root / "latency.jsonl").open("x", encoding="utf-8") as stream,
    ):
        try:
            engine.start()
            page = engine.native_page()
            for n in (2, 100):
                rows = []
                for i in range(-1, 12):
                    # Rotate ABBA and BAAB so all four positions see both variants.
                    first = (i + i // 2) % 2
                    for arm in (first, 1 - first):
                        probes = []
                        times = lab.run(engine, writer, store, cases, url, n, i, arm)
                        browser = page.evaluate(TIMES)
                        row = dict(
                            n=n, i=i, arm=arm, first=first, probes=probes, **times, **browser
                        )
                        print(json.dumps(row), file=stream, flush=True)
                        if i >= 0:
                            rows.append(row)
                for group in (False, True):
                    samples = [r for r in rows if (r["saved"] >= 100) == group]
                    if samples:
                        print(
                            n,
                            group,
                            len(samples),
                            {
                                k: round(median(r[k] for r in samples), 2)
                                for k in (
                                    "saved",
                                    "prepare",
                                    "queue",
                                    "response",
                                    "transfer",
                                    "render",
                                    "dom",
                                    "age",
                                )
                            },
                            flush=True,
                        )
        finally:
            engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]))
