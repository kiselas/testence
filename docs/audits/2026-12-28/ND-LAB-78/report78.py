"""Join real selector hits and misses to DOM mutation and bound Python time."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from sweep import ARMS, HASHES, PAIRS, base, cell, check_plans

from orders78 import DELAYS  # isort: skip
from phases import combine  # isort: skip
from read76 import cases  # isort: skip
from verify77 import mutate, stats  # isort: skip


def boundaries(path, row, samples, trace):
    calls, node, cdp = trace
    spans = base.read(path / f"spans-{row['number']}.json")
    check = [r for r in spans if r[0] == "expect_text"][-1]
    wire = [node[r[0]] for r in calls if check[1] / 1e6 <= r[2] <= check[2] / 1e6]
    windows = [
        r[4] for r in spans if r[0] == "wait_text_candidate" and check[1] <= r[1] <= check[2]
    ]
    assert len(windows) == len(wire) == row["attempts"]
    queries = [
        (s, t)
        for _, _, s, t, tag, _ in cdp
        if tag == "querySelectorAll" and wire[0][2] <= s < wire[-1][3] and t is not None
    ]
    assert len(queries) == len(samples)
    matches = []
    for (_, _, hit), (s, t) in zip(samples, queries, strict=True):
        if hit:
            (idx,) = [i for i, r in enumerate(wire) if r[2] <= s <= r[3]]
            matches.append((idx, windows[idx], round(t - wire[idx][3], 3)))
    assert matches[-1][0] == len(wire) - 1
    assert len({r[0] for r in matches}) == len(matches)
    return matches


def join(path, row, trace):
    n = row["number"]
    origin, all_samples = base.read(path / f"samples-{n}.json")
    marks = base.read(path / f"page-{n}.json")["marks"]
    assert marks["origin"] == origin
    change = marks["changed"]
    before = [s for s in all_samples if s[0] < marks["click"]]
    samples = all_samples[len(before) :]
    assert before[-1][2] == samples[-1][2] == 1
    assert all(a <= b <= marks["click"] for a, b, _ in before)
    assert all(marks["click"] <= a <= b and hit in (0, 1) for a, b, hit in samples)
    assert all((a >= change if hit else b <= change) for a, b, hit in samples)
    assert all(x[1] <= y[0] and x[2] <= y[2] for x, y in zip(samples, samples[1:]))
    first = next(i for i, s in enumerate(samples) if s[2])
    check = row["check"]
    # Intersection of the check and the interval after the DOM change.
    lo, hi = (min(check, max(0, row[k])) for k in ("lower", "upper"))
    assert 0 <= lo <= hi <= check
    row.update(
        matches=boundaries(path, row, samples, trace),
        lag=samples[first][0] - change,
        js=sum(b - a for a, b, _ in samples),
        waste=sum(b - a for a, b, hit in samples if not hit),
        miss=first,
        hits=len(samples) - first,
        delta=len(samples) - row["queries"],
        first_js=samples[0][1] - samples[0][0],
        hit_js=samples[first][1] - samples[first][0],
        ready_lo=lo,
        ready_hi=hi,
        waiting_lo=check - hi,
        waiting_hi=check - lo,
        radius=(row["upper"] - row["lower"]) / 2,
        after_click=change - marks["click"] + (row["upper"] + row["lower"]) / 2,
    )


def collect(folder, name, probe, ref):
    path = folder / name
    stamp, _, _ = cell(folder, name)
    assert stamp == ref and stamp[:3] == HASHES
    quality = base.read(path / "ci.json")["quality"]
    assert quality["mode"] == "assurance" and quality["ui_plan"]["id"] == "session.scale"
    assert not quality["errors"] and quality["exit_code"] == 0
    assert base.read(path / "result.json")["counts"] == {
        "POST /login": 32,
        "GET /form": 32,
        "POST /save": 32,
        "GET /state": 96,
        "DELETE /state": 32,
    }
    server = base.read(path / "server.json")
    assert set(map(int, server)) == set(range(32))
    trace = {}
    if probe:
        traces = {f"gw{i}": combine(path, f"gw{i}") for i in range(4)}
        for row in cases(folder, name, dict.fromkeys(ARMS, (15, 85, 100, 100))):
            join(path, row, traces[row["worker"]])
            trace[row["number"]] = row
        assert len(trace) == 32
    batch = []
    for events in base.attempts(path / "runs" / f"session-{name}"):
        n = base.NUMBERS[events[0]["parameters"]["number"]]
        ends = [e for e in events if e["kind"] == "step.end"]
        steps = [e["duration_ms"] for e in ends]
        assert [ends[i]["fingerprint"]["text"] for i in (1, 4)] == ["Pending", "Saved"]
        row = (
            trace.pop(n)
            if probe
            else dict(name=name, number=n, asked=DELAYS[n % len(DELAYS)], server=server[str(n)])
        )
        row.update(s4=steps[3], s5=steps[4], s45=sum(steps[3:5]), attempt=events[-1]["duration_ms"])
        batch.append(row)
    assert len(batch) == 32 and not trace
    return batch


def med(rows, keys):
    return [round(median(r[k] for r in rows), 2) for k in keys]


def report(folder, mode, ref):
    probe = mode == "probe"
    times = base.read(folder / "times.json")
    assert len(times) == 2 * PAIRS[mode]
    print(folder.name)
    for i in range(PAIRS[mode]):
        check_plans(folder, i, ARMS)
    mutate(folder / "p0-candidate")
    keys = ["s4", "s5", "s45", "attempt"]
    for arm in ARMS:
        rows = []
        for i in range(PAIRS[mode]):
            name = f"p{i}-{arm}"
            batch = collect(folder, name, probe, ref)
            times[name].update({k: median(r[k] for r in batch) for k in keys})
            rows.extend(batch)
        (folder / f"{arm}.json").write_text(json.dumps(rows))
        print(arm, keys, med(rows, keys))
        fields = keys[:3]
        if probe:
            fields += [
                "check",
                "waiting_lo",
                "waiting_hi",
                "ready_lo",
                "ready_hi",
                "miss",
                "lag",
                "hit_js",
                "js",
                "query_ms",
                "outside",
                "after_click",
            ]
            print(
                "totals",
                {
                    k: round(sum(r[k] for r in rows), 2)
                    for k in (
                        "attempts",
                        "queries",
                        "miss",
                        "hits",
                        "js",
                        "waste",
                        "query_ms",
                        "outside",
                        "check",
                    )
                },
            )
            print(
                "nonzero delta", [(r["name"], r["number"], r["delta"]) for r in rows if r["delta"]]
            )
            for k in ("radius", "lag", "check", "s4", "hit_js", "after_click"):
                print(k, stats([r[k] for r in rows]))
            print(
                "earlier hits by window / CDP reply after Node end",
                Counter((ms, lag > 0) for r in rows for _, ms, lag in r["matches"][:-1]),
            )
            print("max check", max(rows, key=lambda r: r["check"]))
        print(fields)
        for spec in dict.fromkeys(DELAYS):
            subset = [r for r in rows if r["asked"] == spec]
            print(spec, med(subset, fields))
    for k in keys + ["pytest", "through", "process"]:
        diffs = [times[f"p{i}-candidate"][k] - times[f"p{i}-base"][k] for i in range(PAIRS[mode])]
        print(k, round(median(diffs), 2), [round(x, 2) for x in diffs])


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    ref = cell(root / "pilot", "p0-candidate")[0]
    collect(root / "pilot", "p0-candidate", True, ref)
    for folder in sys.argv[2:]:
        report(root / folder, folder.split("-")[0], ref)
