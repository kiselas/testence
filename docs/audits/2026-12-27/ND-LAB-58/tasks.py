"""Calibrate long-task reporting against the same isolated selector markers as ND-LAB-57."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "ND-LAB-57"
sys.path.insert(0, str(LAB))
import trial  # noqa: E402
from analyze import FUZZ, analyze, gap  # noqa: E402

start = trial.pulse


def observe(page, active):
    start(page, active)
    page.evaluate("""()=>{
        if(!PerformanceObserver.supportedEntryTypes.includes('longtask'))
            throw Error('missing Long Tasks API');
        const state=window.lab57;
        state.jobs=[];
        const record=entries=>{
            for (const e of entries) state.jobs.push([e.startTime,e.duration]);
        };
        const observer=new PerformanceObserver(list=>record(list.getEntries()));
        observer.observe({type:'longtask'});
        Object.defineProperty(state,'end',{configurable:true,set(value){
            record(observer.takeRecords());
            observer.disconnect();
            Object.defineProperty(state,'end',{value,enumerable:true});
        }});
    }""")


def overlap(a, b, x, y):
    return max(0, min(b, y) - max(a, x))


def inspect(root, label, pairs):
    ok = analyze(root, label, pairs)
    rows = json.loads((root / (label + "-analysis.json")).read_bytes())
    docs = [json.loads(line) for line in (root / (label + ".jsonl")).read_text().splitlines()]
    node = json.loads((root / (label + "-node.json")).read_bytes())
    calls = {c[0]: c[2:] for c in node["calls"] if c[1] == "getAttribute"}
    result = []
    for j, d in enumerate(docs):
        state = d["state"]
        jobs = state["jobs"]
        local = rows[j * d["n"] : (j + 1) * d["n"]]
        lo = max(r["sent"] - r["begin"] for r in local) - FUZZ
        hi = min(r["reply"] - r["end"] for r in local) + FUZZ
        assert lo <= hi
        for r in local:
            if r["wire"] < 100 and not r["error"]:
                continue
            a, b = calls[r["key"]]
            left, right = a - lo + FUZZ, b - hi - FUZZ
            assert state["begin"] <= left < right <= state["end"]
            phases = [(c[4] or c[1], round(c[3] - c[2], 2)) for c in node["cdp"] if a <= c[2] < b]
            print("cdp", r["key"], phases, "gap in rpc", round(gap(state["ticks"], left, right), 2))
            busy = max([overlap(left, right, t, t + duration) for t, duration in jobs], default=0)
            if label == "queue" and r["index"] == 10:
                assert busy > 95
            item = [
                r["key"],
                r["size"],
                r["index"],
                round(r["wire"], 2),
                round(r["pre_low"], 2),
                round(r["page_gap"], 2),
                round(busy, 2),
                jobs,
            ]
            print("task", item)
            result.append(item)
    print("summary", label, "jobs", sum(len(d["state"]["jobs"]) for d in docs), "slow", len(result))
    return ok


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    name = sys.argv[2]
    count = int(sys.argv[3])
    if not folder.exists():
        folder.mkdir()
        trial.inputs(folder)
    if not (folder / (name + ".jsonl")).exists():
        os.environ["LAB57_DRIVER"] = str(folder / (name + "-pulse.json"))
        os.environ["NODE_OPTIONS"] = (
            os.environ.get("NODE_OPTIONS", "") + f' --require="{(LAB / "pulse.cjs").as_posix()}"'
        )
        with patch("profile_reads.main", trial.execute), patch.object(trial, "pulse", observe):
            trial.profile(folder, name)
    assert inspect(folder, name, count)
