"""Cross-series counts and the clocks for selected outliers from the December run."""

import sys
from collections import Counter
from pathlib import Path
from statistics import median, quantiles

from phases import align, lines, read


def summary(base):
    total = Counter()
    stages = Counter()
    for name in "direct2 pilot short large largeWire shortWire beat2Wire beat100Wire tasks100Wire tasks2Wire tasksPilotWire".split():
        p = base / name
        cycles = lines(p / "cycles.jsonl")
        cases = {r["case"] for r in cycles if r["fault"] == "ok" and r["i"] >= 0}
        events = lines(p / "source/run.jsonl")
        assert len(cycles) == 48 and len(cases) == 40 and len(events) == 4988
        assert sum(e["kind"] == "assertion" for e in events) == 1582
        assert name + " rejected 13 mutations" in (base / (name + ".log")).read_text(
            encoding="utf-8"
        )
        total.update(cycles=len(cycles), events=len(events), proofs=1582)
        if name == "direct2":
            times = [r["cycle"] for r in cycles if r["case"] in cases]
            print(name, median(times), quantiles(times, n=20, method="inclusive")[-1], sum(times))
            continue
        py, node = read(p / "python.json"), read(p / "driver.json")
        cmds = {c[0]: c for c in py["calls"]}
        rows = lines(p / "phases.jsonl")
        total.update(python=len(cmds), cdp=len(node["cdp"]), steps=len(rows))
        if name in ("pilot", "tasksPilotWire"):
            continue
        subset = [r for r in rows if r["case"] in cases]
        long = [r for r in subset if r["wall"] >= 300]
        stages.update(r["step"] for r in long)
        counts = Counter(r["step"] for r in long)
        checks = [r for r in subset if 4 <= int(r["step"][1:]) <= 33]
        assert len(checks) == 1200
        durations = []
        for r in checks:
            last = cmds[r["first"] + r["calls"] - 1]
            assert last[1] == "evaluateExpression"
            durations.append(last[4] - last[2])
        print(
            name,
            counts,
            "slow GC and pipe maxima",
            max([round(r["gc"], 2) for r in long] or [0]),
            max([round(r["pre"] + r["post"], 2) for r in long] or [0]),
            "fingerprint",
            round(median(durations), 3),
            round(sum(durations) / 40, 2),
        )
    print(total, stages)


def detail(base):
    p = base / "beat100Wire"
    py, node, pages = [read(p / (k + ".json")) for k in ("python", "driver", "page")]
    cycles = lines(p / "cycles.jsonl")
    lo, hi = align(py, node)
    offset = (lo + hi) / 2
    for name, step in (
        ("ok-1-1-0", "s32"),
        ("ok-1-6-0", "s1"),
        ("ok-0-6-1", "s2"),
        ("ok-1-3-0", "s35"),
    ):
        start, end = [
            r[4] if r[2] == "step.start" else r[3] for r in py["steps"] if r[:2] == [name, step]
        ]
        print(name, step, round(end - start, 3))
        page = next(x for x, y in zip(pages, cycles) if y["case"] == name)
        delta = (page["start"] + page["end"]) / 2 - page["beats"][-1]
        print("nav", page["nav"], "page offset", delta - start)
        print(
            "ticks",
            [
                (round(a + delta - start, 2), round(b + delta - start, 2))
                for a, b in zip(page["beats"], page["beats"][1:])
                if b - a > 100
            ],
        )
        print(
            "python",
            [
                (key, m, round(s - start, 2), round(t - start, 2))
                for key, m, s, f, t in py["calls"]
                if s >= start and t <= end
            ],
        )
        print(
            "node",
            [
                (key, m, round(s + offset - start, 2), round(t + offset - start, 2))
                for key, m, s, t in node["cdp"]
                if s + offset < end and t + offset > start and t - s > 20
            ],
        )
        print("uncertainty", (page["end"] - page["start"] + hi - lo) / 2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    summary(root)
    detail(root)
