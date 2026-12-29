"""Join the three clocks on each order; never add overlapping CDP work."""

import json
import sys
from pathlib import Path
from statistics import median

from orders76 import DELAYS
from sources import ARMS

from phases import base, cell, combine, measure, results71  # isort: skip


def cases(folder, name, arms=ARMS):
    path = folder / name
    _, _, steps = cell(folder, name)
    assert len(steps) == 32
    arm = name.split("-")[-1]
    server = base.read(path / "server.json")
    traces = {f"gw{i}": combine(path, f"gw{i}") for i in range(4)}
    network = {}
    for worker, (_, rpc, _) in traces.items():
        events = base.read(path / f"node-{worker}.json")["network"]
        clicks = [key for key, v in rpc.items() if v[1] == "click"]
        assert len(events) == 2 * len(clicks)
        for i, k in enumerate(clicks):
            req, res = events[2 * i : 2 * i + 2]
            assert rpc[k][2] <= req[0] <= res[0]
            network[worker, k] = res[0]
    for rows in base.attempts(path / "runs" / f"session-{name}"):
        worker = rows[0]["worker"]
        n = base.NUMBERS[rows[0]["parameters"]["number"]]
        spans = base.read(path / f"spans-{n}.json")
        before, check = [i for i, r in enumerate(spans) if r[0] == "expect_text"]
        ends = [i for i, r in enumerate(spans) if r[0] == "step.end"]
        trace = traces[worker]
        pre = measure(spans, trace, before, ends[1])
        assert pre["first"] == 99
        row = measure(spans, trace, check, ends[4])
        windows = [r[4] for r in spans[check + 1 : ends[4]] if r[0] == "wait_text_candidate"]
        assert windows == list((arms[arm] + (250,) * 8)[: len(windows)])
        calls, rpc, cdp = trace
        start, stop = [v / 1e6 for v in spans[check][1:3]]
        ids = [r[0] for r in calls if start <= r[2] <= stop]
        assert len(ids) == len(windows)
        key = max(k for k in rpc if k < ids[0] and rpc[k][1] == "click")
        response = network.pop((worker, key))
        a, b = rpc[ids[0]][2], rpc[ids[-1]][3]
        assert response <= b
        qs = [
            (s, t)
            for _, method, s, t, tag, e in cdp
            if a <= s < b and tag == "querySelectorAll" and t is not None
        ]
        assert len(qs) == row["queries"]
        receipt = base.read(path / f"page-{n}.json")
        stamps = receipt["marks"]
        assert stamps["trusted"] and n == stamps["n"]
        requested = (stamps["server"], stamps["paint"])
        assert requested == DELAYS[n % len(DELAYS)]
        assert stamps["click"] <= stamps["response"] <= stamps["changing"] <= stamps["changed"]
        bounds = receipt["bounds"]
        lo = max(pair[0] for pair in bounds) - 0.1
        hi = min(pair[1] for pair in bounds) + 0.1
        assert lo <= hi and stop >= lo + stamps["changed"]
        (event,) = [e for e in rows if e["kind"] == "test.waits"]
        saved = [
            r
            for r in event["top"]
            if r["op"] == "expect_text" and r["detail"] == "testid='message' == 'Saved'"
        ]
        assert len(saved) <= 1 and event["by_op"]["expect_text"]["n"] == 2
        if saved:
            assert saved[0]["ok"]
        ends = [r for r in rows if r["kind"] == "step.end"]
        assert (
            ends[1]["fingerprint"]["text"] == "Pending"
            and ends[4]["fingerprint"]["text"] == "Saved"
        )
        yield dict(
            row,
            name=name,
            worker=worker,
            number=n,
            step=ends[4]["duration_ms"],
            before=sum(t <= response for s, t in qs),
            asked=requested,
            server=server[str(n)],
            response=stamps["response"] - stamps["click"],
            render=stamps["changed"] - stamps["response"],
            lower=stop - hi - stamps["changed"],
            upper=stop - lo - stamps["changed"],
            gap=(abs(saved[0]["ms"] - row["check"]) if saved else None),
        )
    assert not network


def summarize(rows, arm):
    gaps = [r["gap"] for r in rows if r["gap"] is not None]
    print(
        arm,
        "n/top/gap",
        len(rows),
        len(gaps),
        round(max(gaps), 3),
        "max interval",
        round(max(r["upper"] - r["lower"] for r in rows), 3),
    )
    for k in (
        "attempts",
        "queries",
        "before",
        "response",
        "render",
        "check",
        "outside",
        "lower",
        "upper",
        "step",
    ):
        values = [r[k] for r in rows]
        print(k, round(sum(values), 1), results71.stats(values))
    for spec in DELAYS:
        group = [r for r in rows if tuple(r["asked"]) == spec]
        print(
            spec,
            len(group),
            sum(r["queries"] for r in group),
            *(
                round(median(r[k] for r in group), 2)
                for k in ("server", "response", "render", "lower", "upper", "step")
            ),
            *[round(results71.stats([r[k] for r in group])[1], 2) for k in ("lower", "upper")],
        )


def report(folder, arms=ARMS, pairs=6):
    data = base.read(folder / "times.json")
    table = data["results"]
    assert len(table) == len(arms) * pairs
    for arm in arms:
        names = [f"p{i}-{arm}" for i in range(pairs)]
        if folder.name == "probe":
            rows = [r for name in names for r in cases(folder, name, arms)]
            assert len(rows) == pairs * 32
            summarize(rows, arm)
            (folder / f"{arm}.json").write_text(json.dumps(rows))
        for k in ("pytest", "through", "process", "s5"):

            def value(r):
                return r[k] if k != "s5" else median(v[4] for v in r["steps"].values())

            times = [value(table[name]) for name in names]
            changes = [t - value(table[f"p{i}-base"]) for i, t in enumerate(times)]
            print(
                arm,
                k,
                round(median(times), 2),
                round(median(changes), 2),
                [round(v, 1) for v in changes],
            )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    if root.name == "pilot":
        summarize(list(cases(root, "p0-base")), "base")
    else:
        report(root)
