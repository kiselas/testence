"""Identify the renderer thread by a local User Timing marker on each document.

Keep numeric spans, event types and validated Chromium task labels. Omit URLs,
screenshots, page data, process metadata or the unfiltered CDP recording.
"""

import json
import os
import re
import sys
import time
from pathlib import Path
from unittest.mock import patch

from tasks import LAB, inspect, observe, overlap, trial

PREFIX = "lab58-"
CATEGORIES = "-*,toplevel,devtools.timeline,blink.user_timing,v8"


class Trace:
    def __init__(self):
        self.events = []
        self.done = []
        self.marks = {}
        self.pages = 0
        self.session = None
        self.recording = False

    def collect(self, data):
        for event in data["value"]:
            name = event.get("name", "")
            if name.startswith(PREFIX) and event["cat"] == "blink.user_timing":
                self.marks.setdefault(name, []).append(
                    (event["pid"], event["tid"], event["ts"] / 1000)
                )
            elif event["ph"] == "X" and event.get("dur", 0) >= 5000:
                if name == "ThreadControllerImpl::RunTask":
                    # Retain only the basename of a C++ source and its static function.
                    src = event.get("args", {})
                    file = Path(str(src.get("src_file", ""))).name
                    fn = str(src.get("src_func", ""))
                    if re.fullmatch(r"[a-zA-Z0-9_-]{1,96}\.(?:cc|h|cpp)", file):
                        name += " " + file
                    if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_:]{0,120}", fn):
                        name += " " + fn
                self.events.append(
                    (
                        event["pid"],
                        event["tid"],
                        event["ts"] / 1000,
                        event["dur"] / 1000,
                        event.get("tdur", -1) / 1000,
                        name,
                    )
                )

    def begin(self, page):
        if self.session is None:
            self.session = page.context.browser.new_browser_cdp_session()
            self.session.on("Tracing.dataCollected", self.collect)
            self.session.on("Tracing.tracingComplete", lambda data: self.done.append(data))
            self.session.send(
                "Tracing.start", dict(categories=CATEGORIES, transferMode="ReportEvents")
            )
            self.recording = True

    def pulse(self, page, active):
        self.begin(page)
        observe(page, active)
        page.evaluate(
            """label=>{
            const state=window.lab57;
            const setter=Object.getOwnPropertyDescriptor(state,"end").set;
            state.startMark=performance.mark(label+"-a").startTime;
            Object.defineProperty(state,"end",{configurable:true,set(value){
                state.endMark=performance.mark(label+"-b").startTime;
                setter(value);
            }});
        }""",
            f"{PREFIX}{self.pages}",
        )
        self.pages += 1

    def flush(self, engine, path):
        if not self.recording:
            return
        self.session.send("Tracing.end")
        deadline = time.monotonic() + 30
        while not self.done and time.monotonic() < deadline:
            engine.native_page().wait_for_timeout(20)
        assert len(self.done) == 1 and not self.done[0].get("dataLossOccurred")
        threads = {tuple(row[:2]) for group in self.marks.values() for row in group}
        events = [e for e in self.events if e[:2] in threads]
        with path.open("x") as stream:
            json.dump(dict(marks=self.marks, events=events), stream)
        self.session.detach()


def profile(root, label):
    trace = Trace()
    stop = trial.PlaywrightCdpEngine.stop

    def finish(engine, *, keep_browser=False):
        try:
            trace.flush(engine, root / (label + "-spans.json"))
        finally:
            stop(engine, keep_browser=keep_browser)

    os.environ["LAB57_DRIVER"] = str(root / (label + "-pulse.json"))
    os.environ["NODE_OPTIONS"] = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{(LAB / "pulse.cjs").as_posix()}"'
    )
    with (
        patch.object(trial.PlaywrightCdpEngine, "stop", finish),
        patch("profile_reads.main", trial.execute),
        patch.object(trial, "pulse", trace.pulse),
    ):
        trial.profile(root, label)


def review(root, label):
    raw = json.loads((root / (label + "-spans.json")).read_bytes())
    node = json.loads((root / (label + "-node.json")).read_bytes())
    calls = {c[0]: c[2:] for c in node["calls"] if c[1] == "getAttribute"}
    docs = [json.loads(line) for line in (root / (label + ".jsonl")).read_text().splitlines()]
    rows = json.loads((root / (label + "-analysis.json")).read_bytes())
    assert len(raw["marks"]) == 2 * len(docs)
    results = []
    for i, doc in enumerate(docs):
        state = doc["state"]
        ((pid, tid, a),) = raw["marks"][f"{PREFIX}{i}-a"]
        ((other_pid, other_tid, b),) = raw["marks"][f"{PREFIX}{i}-b"]
        assert (pid, tid) == (other_pid, other_tid)
        assert abs(b - a - (state["endMark"] - state["startMark"])) < 1
        shift = a - state["startMark"]
        local = rows[i * doc["n"] : (i + 1) * doc["n"]]
        lo = max(r["sent"] - r["begin"] for r in local) - 0.25
        hi = min(r["reply"] - r["end"] for r in local) + 0.25
        for r in local:
            if r["wire"] < 100 and not r["error"]:
                continue
            start, end = calls[r["key"]]
            left, right = start - lo + shift + 0.5, end - hi + shift - 0.5
            assert a <= left < right <= b
            spans = []
            for pp, tt, t, duration, cpu, kind in raw["events"]:
                if (pp, tt) != (pid, tid):
                    continue
                common = overlap(left, right, t, t + duration)
                if common >= 5:
                    spans.append(
                        (
                            round(common, 2),
                            kind,
                            round(duration, 2),
                            round(cpu, 2) if cpu >= 0 else None,
                        )
                    )
            results.append((r, spans))
            print("spans", r["key"], round(r["wire"], 2), sorted(spans, reverse=True)[:8])
            if label.startswith(("spin", "queue")) and r["index"] == 10:
                assert spans and max(t[0] for t in spans) > 95
    return results


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    name = sys.argv[2]
    n = int(sys.argv[3])
    if not (folder / (name + ".jsonl")).exists():
        profile(folder, name)
    ok = inspect(folder, name, n)
    review(folder, name)
    assert ok
