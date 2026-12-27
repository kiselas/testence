"""Link every local response to one document, driver call and renderer lifecycle."""

import json
import sys
from pathlib import Path
from statistics import median

from delivery import HERE, MODES, PAIRS

sys.path.insert(0, str(HERE.parent / "ND-LAB-57"))
from check_orders import audit, click_trace, compare, negatives, read_raw_run, reject  # noqa: E402
from orders import COUNT  # noqa: E402

FIELDS = (
    "rpc",
    "navigate",
    "server",
    "wait",
    "after_min",
    "finish",
    "dom",
    "load",
    "tail",
    "remaining",
)


def read(path):
    return json.loads(path.read_bytes())


def match(net, node, server, until):
    commands = [c for c in node["calls"] if c[1] == "goto"]
    assert commands and len(commands) == len(net)
    events = []
    for (key, _, a, b), n in zip(commands, net, strict=True):
        ident = n["id"]
        assert type(ident) is int and 1 <= ident <= len(server)
        s = server[ident - 1]
        assert s["id"] == ident and s["path"] == n["path"]
        assert s["begin"] <= s["ready"] <= s["done"]
        assert n["status"] == 200 and n["protocol"] == "http/1.0" and not n["cached"]
        assert n["bytes"] > 0 and 0 <= n["send"] <= n["sent"] <= n["headers"] <= n["headersEnd"]
        (nav,) = [r for r in node["cdp"] if r[1] == "Page.navigate" and a <= r[2] < b]
        assert nav[5] is False and nav[2] <= nav[3] <= b
        dom, load = n["DOMContentLoaded"], n["load"]
        observed = n[until + "Seen"]
        assert a <= n["request"] <= n["reported"] <= n["DOMContentLoadedSeen"] <= n["loadSeen"]
        assert observed <= b
        sent = n["origin"] + n["send"]
        headers = n["origin"] + n["headers"]
        assert n["start"] <= sent <= headers <= n["finished"] <= dom <= load
        events.append(
            dict(
                id=ident,
                key=key,
                bytes=n["bytes"],
                path=s["path"],
                rpc=b - a,
                navigate=nav[3] - nav[2],
                server=s["done"] - s["begin"],
                wait=n["headers"] - n["sent"],
                finish=n["finished"] - headers,
                dom=dom - n["finished"],
                load=load - dom,
                tail=b - observed,
                remaining=max(0, n["loadSeen"] - b),
                delta=headers - s["done"],
                low=sent - s["begin"],
                high=headers - s["ready"],
            )
        )
    return events


def verify(rows, count):
    assert sorted(r["id"] for r in rows) == list(range(1, count + 1))
    # Bound one server-to-CDP offset from order alone, across all processes on this host.
    upper = min(r["high"] for r in rows)
    assert max(r["low"] for r in rows) <= upper
    for row in rows:
        # Positive part of the interval from returning from the last write to first headers.
        row["after_min"] = max(0, row["delta"] - upper)


def stats(label, rows):
    print(
        label,
        len(rows),
        *[round(median(r[k] for r in rows), 3) for k in FIELDS],
        "peak",
        round(max(r["rpc"] for r in rows), 2),
    )


def pages(root, control):
    summaries = read(root / "summary.json")
    assert len(summaries) == (1 if control else 2 * PAIRS)
    groups = {}
    hits = []
    evaluated = []
    for receipt in summaries:
        label = receipt["label"]

        def get(suffix):
            return read(root / (label + "-" + suffix + ".json"))

        net, node, server, raw = get("net"), get("node"), get("server"), get("spans")
        rows = match(net, node, server, "load")
        count = 2 if control else 24
        verify(rows, count)
        assert (
            len(server) == count
            and count * 66 == receipt["reads"]
            and len(raw["marks"]) == 2 * count
        )
        measured = get("analysis")
        assert len(measured) == count * 66
        assert [x[0] for x in receipt["slow"]] == [
            r for r in measured if r["wire"] >= 100 or r["error"]
        ]
        assert [r["id"] for r in rows] == list(range(1, count + 1))
        if control:
            assert rows[0]["server"] >= 139 and rows[0]["wait"] >= 139 and rows[1]["dom"] >= 139
            reject(match, [dict(net[0], cached=True), net[1]], node, server, "load")
            reject(match, [dict(net[0], id=2), net[1]], node, server, "load")
            reject(match, [dict(net[0], finished=net[0]["load"] + 5), net[1]], node, server, "load")
            reject(verify, rows[:1] * 2, count)
            reject(verify, [dict(rows[0], low=rows[1]["high"] + 1), rows[1]], count)
        for i, (r, n) in enumerate(zip(rows, net, strict=True)):
            ((pid, tid, a),) = raw["marks"][f"lab58-{i}-a"]
            assert n["load"] <= a
            # Tracing starts after the initial goto. Count complete EvaluateScript intervals.
            if i:
                tasks = [
                    min(t + d, n["DOMContentLoaded"]) - max(t, n["finished"])
                    for pp, tt, t, d, _, kind in raw["events"]
                    if (pid, tid) == (pp, tt) and kind == "EvaluateScript"
                ]
                evaluated.append(sum(x for x in tasks if x >= 5))
            for pp, tt, t, d, cpu, kind in raw["events"]:
                if (
                    (pid, tid) != (pp, tt)
                    or d < 100
                    or not kind.endswith(" widget_base.cc Shutdown")
                ):
                    continue
                common = min(t + d, n["DOMContentLoaded"]) - max(t, n["finished"])
                if common >= 5:
                    hits.append(
                        dict(label=label, key=r["key"], duration=d, overlap=common, cpu=cpu)
                    )
        groups[label] = rows
        stats(label, rows)
    print("shutdown before DOMContentLoaded", hits)
    if not control:
        print(
            "EvaluateScript >=5ms", sum(x > 0 for x in evaluated), len(evaluated), median(evaluated)
        )
        assert set(groups) == {f"marked-http-{m}-{i}" for m in MODES for i in range(PAIRS)}
        for i in range(PAIRS):
            left, right = [groups[f"marked-http-{m}-{i}"] for m in MODES]
            assert [(r["bytes"], r["path"]) for r in left] == [
                (r["bytes"], r["path"]) for r in right
            ]
        for n in (3, 1000):
            pairs = [
                (a, b)
                for i in range(PAIRS)
                for a, b in zip(
                    groups[f"marked-http-split-{i}"], groups[f"marked-http-joined-{i}"], strict=True
                )
                if a["path"].startswith(f"/{n}.")
            ]
            for k in ("rpc", "server"):
                delta = [b[k] - a[k] for a, b in pairs]
                print(n, k, "paired", round(median(delta), 4), "wins", sum(x < 0 for x in delta))
        for mode in MODES:
            for n in (3, 1000):
                stats(
                    f"{mode}-{n}",
                    [
                        r
                        for k, g in groups.items()
                        if mode in k
                        for r in g
                        if r["path"].startswith(f"/{n}.")
                    ],
                )
    (root / "phases.json").write_text(json.dumps(dict(groups=groups, hits=hits), indent=2))
    assert all(r["ok"] for r in summaries)


def orders(root):
    times = read(root / "times.json")
    assert len(times) == 2 * PAIRS
    groups = {}
    ref = None
    for i in range(PAIRS):
        reports = []
        for mode in MODES:
            path = root / f"p{i}-{mode}-marked"
            reads, clicks, work, timing = audit(path, "marked")
            assert len(reads) == 5 * COUNT and len(clicks) == 4 * COUNT
            events = read_raw_run(path / "runs" / ("session-" + path.name))
            assert not any("fingerprint_issue" in e for e in events)
            if i == 0:
                negatives(path)
            if ref is None:
                ref = work
            assert work == ref
            reports.append(timing)
            server = read(path / "server.json")
            rows = []
            for w in range(4):
                worker = f"gw{w}"
                node = click_trace(path / f"node-{worker}.json")
                net = read(path / f"node-{worker}.json.net")
                docs = match(net, node, server, "DOMContentLoaded")
                ids = [r["order"] for r in reads if r["worker"] == worker and r["step"] == 4]
                rows.extend(dict(r, worker=worker, order=j) for r, j in zip(docs, ids, strict=True))
            assert len(server) == COUNT
            verify(rows, COUNT)
            starts = {
                e["proof_id"]: (e["worker"], int(e["test"].split("[")[-1][:-1]))
                for e in events
                if e["kind"] == "test.start"
            }
            steps = {
                starts[e["proof_id"]]: e["duration_ms"]
                for e in events
                if e["kind"] == "step.end" and e["step"] == "s1"
            }
            assert len(steps) == COUNT
            for row in rows:
                row["step"] = steps[row["worker"], row["order"]]
                assert row["step"] + 1 >= row["rpc"]
            assert all(r["path"] == "/form" for r in rows)
            assert sorted(r["order"] for r in rows) == list(range(COUNT))
            stats(path.name, rows)
            groups[path.name] = rows
        assert compare(*reports)["workload"]["wall_change_pct"] is not None
    for i in range(PAIRS):
        lengths = [sorted((r["id"], r["bytes"]) for r in groups[f"p{i}-{m}-marked"]) for m in MODES]
        assert lengths[0] == lengths[1]
    for mode in MODES:
        local = [r for k, g in groups.items() if mode in k for r in g]
        stats(mode, local)
        print(
            mode,
            "step",
            median(r["step"] for r in local),
            "before load seen",
            sum(r["remaining"] > 0 for r in local),
        )
    print(
        "paired",
        [
            round(times[f"p{i}-joined-marked"] - times[f"p{i}-split-marked"], 4)
            for i in range(PAIRS)
        ],
    )
    (root / "phases.json").write_text(json.dumps(groups, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    print(*FIELDS)
    if sys.argv[2] == "orders":
        orders(root)
    else:
        pages(root, sys.argv[2] == "control")
