"""Check the unchanged controls, and locate searches completed before the response."""

import json
import sys
from pathlib import Path
from statistics import median

from phases import base, results71


def pending_searches(path):
    phases = base.read(path / "phases.json")
    for worker in ("gw0", "gw1", "gw2", "gw3"):
        node = base.read(path / f"node-{worker}.json")
        clicks = [i for i, r in enumerate(node["calls"]) if r[1] == "click"]
        orders = [r for r in phases if r["worker"] == worker and r["label"] == "saved"]
        assert len(node["network"]) == 2 * len(clicks)
        for i, (click, order) in enumerate(zip(clicks, orders, strict=True)):
            req, resp = node["network"][2 * i : 2 * i + 2]
            key, _, begin, _ = node["calls"][click]
            assert begin <= req[0] <= resp[0]
            assert node["calls"][click + 1][1] == "getAttribute"
            waits = node["calls"][click + 2 : click + 2 + order["attempts"]]
            assert all(r[1] == "waitForSelector" for r in waits)
            first, last = waits[0][2], waits[-1][3]
            assert resp[0] <= last
            queries = [
                (s, t)
                for _, method, s, t, tag, e in node["cdp"]
                if first <= s < last and tag == "querySelectorAll"
            ]
            assert len(queries) == order["queries"]
            assert req[1] <= resp[1] and resp[2] <= resp[3]
            yield (resp[0] - first, len(queries), order["step"])
            if len(queries) > 10:
                print(
                    path.name,
                    worker,
                    key,
                    order["number"],
                    len(queries),
                    sum(t <= resp[0] for s, t in queries),
                    round(resp[0] - first, 2),
                    round(last - first, 2),
                    round((resp[1] - req[1]) * 1000, 2),
                    round(resp[3] - resp[2], 2),
                )


def saved_waits(path):
    phases = base.read(path / "phases.json")
    observations = []
    for attempt in base.attempts(path / "runs" / f"session-{path.name}"):
        (event,) = (r for r in attempt if r["kind"] == "test.waits")
        number = base.NUMBERS[event["parameters"]["number"]]
        measured = [r for r in phases if r["number"] == number and r["worker"] == event["worker"]]
        assert len(measured) == event["by_op"]["expect_text"]["n"] == 2
        for row in measured:
            detail = f"testid='message' == '{row['label'].capitalize()}'"
            hits = [t for t in event["top"] if t["op"] == "expect_text" and t["detail"] == detail]
            assert len(hits) <= 1
            if hits:
                assert hits[0]["ok"]
            observations.append(
                (row["label"], row["attempts"], abs(row["check"] - hits[0]["ms"]) if hits else None)
            )
    assert len(observations) == 64
    for label in ("pending", "saved"):
        records = [row for row in observations if row[0] == label]
        gaps = [r[2] for r in records if r[2] is not None]
        assert len(records) == 32
        print(
            "top",
            path.name,
            label,
            len(gaps),
            len(records) - len(gaps),
            sum(r[1] - 1 for r in records),
            round(max(gaps), 3) if gaps else None,
        )


def verify(root):
    network = []
    final = root.name == "final"
    if not final:
        for case in ("initial", "window"):
            network.extend(pending_searches(root / case))
    groups = (
        (("stock", 4), ("large", 4), ("probe", 2))
        if final
        else (("stock", 6), ("large", 4), ("exact/probe", 2), ("exact/stock", 4))
    )
    reference = base.read(root.parent / "stock/times.json")["identity"] if final else None
    for name, n in groups:
        path = root / name
        data = base.read(path / "times.json")
        if reference is None:
            reference = data["identity"]
        assert reference == data["identity"]
        assert len(data["times"]) == len(data["samples"]) == 2 * n
        for arm in ("base", "candidate"):
            ids = [f"p{i}-{arm}" for i in range(n)]
            print(
                name,
                arm,
                "pytest/through/process",
                *[
                    round(median(data["times"][k][metric] for k in ids), 1)
                    for metric in ("pytest", "through", "process")
                ],
            )
            for step in ("s2", "s4", "s5"):
                samples = [x for k in ids for x in data["samples"][k][step]]
                assert len(samples) == 32 * n
                print(step, len(samples), results71.stats(samples), sum(x >= 470 for x in samples))
            if path.name == "probe":
                first = [
                    r
                    for label in ids
                    for r in base.read(path / label / "phases.json")
                    if r["label"] == "pending"
                ]
                assert len(first) == 64
                for field in ("check", "rpc", "outside", "host", "driver", "query_ms", "returned"):
                    print(arm, field, results71.stats([round(r[field], 4) for r in first]))
                for label in ids:
                    saved_waits(path / label)
                    network.extend(pending_searches(path / label))
        case = path / "p0-candidate"
        log = case / "runs/session-p0-candidate/run-gw0.jsonl"
        events = list(map(json.loads, log.read_bytes().splitlines()))
        results71.mutate(events, results71.load_plan(case / "plan.json"))
    assert len(network) == (128 if final else 192)
    for late in (False, True):
        group = [v for v in network if (v[0] > 0) == late]
        print(
            "after start",
            late,
            len(group),
            sum(v[1] for v in group),
            results71.stats([v[2] for v in group]),
        )


if __name__ == "__main__":
    assert __debug__
    verify(Path(sys.argv[1]))
