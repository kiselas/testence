"""Cross-check each order against its worker and the document's renderer thread."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

LAB = Path(__file__).resolve().parent.parent / "ND-LAB-57"
sys.path.insert(0, str(LAB))
from check_orders import audit, click_trace, compare, negatives, read_raw_run, reject  # noqa: E402
from checkout import COUNT, MODES, PAIRS  # noqa: E402


def document(raw, state, reads, clicks, calls):
    marks = raw["marks"]
    assert set(marks) == {"lab58-0-a", "lab58-0-b"}
    ((pid, tid, a),) = marks["lab58-0-a"]
    ((pid2, tid2, b),) = marks["lab58-0-b"]
    assert (pid, tid) == (pid2, tid2)
    assert abs(b - a - (state["endMark"] - state["startMark"])) < 1
    assert len(reads) == 5 and len(clicks) == 4
    lo = max(r["sent"] - r["begin"] for r in reads) - 0.25
    hi = min(r["reply"] - r["end"] for r in reads) + 0.25
    assert lo <= hi
    shift = a - state["startMark"]
    assert all(e[:2] == [pid, tid] for e in raw["events"])
    events = sorted(
        (t, kind)
        for _, _, t, _, _, kind in raw["events"]
        if kind in ("RequestAnimationFrame", "FireAnimationFrame", "CancelAnimationFrame")
    )
    # The catalog has no application rAF. Require two complete cycles per click.
    assert [kind for t, kind in events] == ["RequestAnimationFrame", "FireAnimationFrame"] * 8
    results = []
    lower, upper = lo - 0.5, hi + 0.5
    for j, c in enumerate(clicks):
        start = calls[c["rpc_id"]] + c["seek"]
        left, right = start - lo + shift + 0.5, start + c["states"] - hi + shift - 0.5
        assert start - hi + shift >= a and start + c["states"] - lo + shift <= b
        # A single offset must place both complete cycles inside each state command.
        t0, t1, t2, t3 = [t for t, kind in events[j * 4 : j * 4 + 4]]
        assert a <= t0 < t1 < t2 < t3 <= b
        lower = max(lower, start + shift - t0)
        upper = min(upper, start + c["states"] + shift - t3)
        assert lower <= upper
        first_overlap = max(0, min(right, t1) - max(left, t0))
        spans = []
        for _, _, t, duration, cpu, kind in raw["events"]:
            if kind in ("RequestAnimationFrame", "FireAnimationFrame", "CancelAnimationFrame"):
                continue
            common = min(t + duration, right) - max(t, left)
            if common >= 5:
                spans.append([common, kind, duration, cpu])
        results.append(
            dict(
                order=c["order"],
                rpc_id=c["rpc_id"],
                states=c["states"],
                gap=c["gap"],
                width=hi - lo,
                index=j + 1,
                first_ms=t1 - t0,
                second_ms=t3 - t2,
                first_overlap=first_overlap,
                spans=sorted(spans, reverse=True),
            )
        )
    return results


def trace(path, reads, clicks):
    result = []
    for i in range(4):
        worker = f"gw{i}"
        node = click_trace(path / f"node-{worker}.json")
        calls = {c[0]: c[2] for c in node["calls"] if c[1] == "click"}
        for line in (path / (worker + ".clocks")).read_text().splitlines():
            doc = json.loads(line)
            number = int(doc["node"].split("[")[-1][:-1])
            raw = json.loads((path / f"{worker}-{number}.spans.json").read_bytes())
            part = [r for r in reads if r["order"] == number]
            assert all(r["worker"] == worker for r in part)
            four = [c for c in clicks if c["order"] == number]
            args = doc["state"], part, four, calls
            rows = document(raw, *args)
            if not result:
                for key in ("missing", "thread", "duration", "frame", "late"):
                    bad = deepcopy(raw)
                    if key == "missing":
                        bad["marks"].clear()
                    if key == "thread":
                        bad["marks"]["lab58-0-b"][0][1] += 1
                    if key == "duration":
                        bad["marks"]["lab58-0-b"][0][2] += 10
                    if key in ("frame", "late"):
                        event = next(e for e in bad["events"] if e[5] == "FireAnimationFrame")
                        if key == "frame":
                            bad["events"].remove(event)
                        else:
                            event[2] = bad["marks"]["lab58-0-b"][0][2]
                    reject(document, bad, *args)
            for row in rows:
                result.append(dict(row, worker=worker, folder=path.name))
    assert len(result) == COUNT * 4
    return result


def main(root):
    times = json.loads((root / "times.json").read_bytes())
    assert len(times) == 2 * PAIRS
    summary = {m: dict(wall=[], states=[], reads=[], trace=[]) for m in MODES}
    ref = None
    for i in range(PAIRS):
        reports = []
        for mode, group in summary.items():
            path = root / f"p{i}-{mode}-marked"
            reads, clicks, work, timing = audit(path, "marked")
            events = read_raw_run(path / "runs" / ("session-" + path.name))
            assert not any("fingerprint_issue" in e for e in events)
            if i == 0:
                negatives(path)
            if ref is None:
                ref = work
            assert work == ref
            group["wall"].append(times[path.name])
            group["states"].extend(c["states"] for c in clicks)
            group["reads"].extend(r["rpc"] for r in reads)
            if mode == "trace":
                group["trace"].extend(trace(path, reads, clicks))
            reports.append(timing)
        assert compare(*reports)["workload"]["wall_change_pct"] is not None
    for mode, g in summary.items():
        print(mode, "wall", g["wall"], median(g["wall"]))
        for key in ("states", "reads"):
            seq = g[key]
            print(key, len(seq), median(seq), max(seq), sum(x >= 100 for x in seq))
    print(
        "paired",
        [round(b - a, 4) for a, b in zip(*(g["wall"] for g in summary.values()), strict=True)],
    )
    for row in summary["trace"]["trace"]:
        if row["states"] >= 100:
            print("slow", row)
    (root / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
