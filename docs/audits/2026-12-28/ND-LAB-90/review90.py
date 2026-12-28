"""Link real click, frame receipt and dialog closure for the same strict Save."""

import json
import math
import sys
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import median

import series90 as lab

sys.path.insert(0, str(lab.HERE.parent / "ND-LAB-81"))
import owners89  # noqa: E402
import review89  # noqa: E402
import trace81  # noqa: E402


def bind(py, node, clock, sample, hidden):
    (click,) = trace81.measure(py, node, clock)
    (receipt,) = node["frames"]
    assert receipt[4] <= sample["marks"]["click"] < sample["marks"]["response"]
    rpc = {c[0]: c for c in py["calls"]}
    remote = {c[0]: c for c in node["calls"]}
    key = click["rpc_id"]
    assert rpc[key][1] == "click"
    assert rpc[key][-1] <= sample["times"]["begin"]
    (nav,) = [c for c in rpc.values() if c[1] == "goto"]
    assert nav[0] < key
    for wire, cmd in zip(sample["wire"], hidden, strict=True):
        assert key < wire["id"] == cmd["id"]
        call = rpc[cmd["id"]]
        matching = remote[cmd["id"]]
        assert call[1] == matching[1] == "waitForSelector"
        assert wire["send"] <= call[2] <= call[3] <= wire["receive"] <= call[-1]
        assert cmd["strict"] is True and cmd["timeout"] == wire["timeout"]
        assert cmd["start"] <= matching[2] <= matching[-1] <= cmd["end"]
    assert abs(click["rpc"] - click["outside"] - click["node"]) < 0.001
    assert (
        abs(
            sum(click[k] for k in ("pre", "lookup", "to_state", "state", "to_mouse", "after"))
            - click["node"]
        )
        < 0.001
    )
    click["navigate"] = nav[-1] - nav[2]
    click["after_nav"] = rpc[key][2] - nav[-1]
    click["to_hidden"] = sample["times"]["begin"] - rpc[key][-1]
    click["first_hidden"] = hidden[0]["id"]
    click["last_hidden"] = hidden[-1]["id"]
    return click


def stamp(e):
    return datetime.fromisoformat(e["ts"]).timestamp() * 1000


def inspect(dest, active):
    ledger = dest / "runs" / f"fresh-{dest.name}"
    records = []
    for i in range(4):
        worker = f"gw{i}"
        events = [
            json.loads(line)
            for line in (ledger / f"run-{worker}.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        case, signature, wait = owners89.inspect(events, False, worker, ledger.name)
        steps = [e for e in events if e["kind"] == "step.start"]
        ends = [e for e in events if e["kind"] == "step.end"]
        (seen,) = [e for e in events if e.get("assertion_id") == "a.visible"]
        (stored,) = [e for e in events if e.get("assertion_id") == "a.stored"]
        assert seen["step"] == "s4" and stored["persistence"]["write_id"]
        assert steps[1]["target"] == "role='button' name='Save'"
        assert (
            steps[1]["seq"]
            < ends[1]["seq"]
            < steps[2]["seq"]
            < ends[2]["seq"]
            < steps[3]["seq"]
            < seen["seq"]
            < ends[3]["seq"]
        )
        row = dict(
            case=case,
            worker=worker,
            signature=signature,
            name=dest.name,
            step_id=ends[1]["event_id"],
            click=ends[1]["duration_ms"],
            hidden=ends[2]["duration_ms"],
            text=ends[3]["duration_ms"],
            visible=stamp(ends[3]) - stamp(steps[1]),
            proof=max(stamp(ends[3]), stamp(stored)) - stamp(steps[1]),
            wait=wait,
        )
        if active:
            py, node, clock, sample, hidden = [
                review89.read(dest / p)
                for p in (
                    f"python-{worker}.json",
                    f"node-{worker}.json",
                    f"node-{worker}.json.ticks",
                    f"sample-{case}.json",
                    f"{worker}.json",
                )
            ]
            row.update(bind(py, node, clock, sample, hidden))
            assert row["rpc"] <= row["click"] + 0.1
            assert sum(c["end"] - c["begin"] for c in sample["calls"]) <= wait + 0.1
        else:
            assert not (dest / f"node-{worker}.json").exists()
        records.append(row)
    return sorted(records, key=lambda r: r["case"])


def common(rows, count):
    return max(
        0,
        max(
            min(v["frame_hi"] for v in group) - max(v["frame_lo"] for v in group)
            for group in combinations(rows, count)
        ),
    )


def describe(items):
    return [
        round(x, 3)
        for x in (
            min(items),
            median(items),
            sorted(items)[math.ceil(0.95 * len(items)) - 1],
            max(items),
        )
    ]


def report(root, name, group, count, watch):
    records = [[], []]
    folder = root / name
    source = review89.read(folder / "report.json")
    for i in range(count):
        for k, arm in enumerate(lab.lab.ARMS):
            active = watch == "driver" or k == 1
            dest = folder / f"p{i}-{arm}"
            batch = inspect(dest, active)
            for j, record in enumerate(batch):
                old = source["rows"][k][i * 4 + j]
                assert all(
                    old[field] == record[field] for field in ("case", "click", "hidden", "text")
                )
                if active:
                    record.update(
                        {
                            "hidden_" + key: old[key]
                            for key in (
                                "driver",
                                "host",
                                "timer",
                                "pipe",
                                "lag_min",
                                "lag_max",
                                "post_timer_min",
                                "post_timer_max",
                                "external",
                            )
                        }
                    )
            records[k].extend(batch)
            if active:
                print(dest.name, "common 2/3/4", *[round(common(batch, n), 3) for n in (2, 3, 4)])
    assert len(records[0]) == len(records[1]) == 4 * count
    for a, b in zip(*records, strict=True):
        assert a["case"] == b["case"] and a["signature"] == b["signature"]
    for key in ("click", "hidden", "wait", "text", "visible", "proof"):
        a, b = ([r[key] for r in side] for side in records)
        print(
            key,
            "base",
            describe(a),
            "check",
            describe(b),
            "paired",
            describe([v - u for u, v in zip(a, b, strict=True)]),
        )
    rows = [r for side in records for r in side if "rpc" in r]
    for key in (
        "navigate",
        "after_nav",
        "rpc",
        "outside",
        "node",
        "pre",
        "lookup",
        "state",
        "frame_gap",
        "to_mouse",
        "after",
        "to_hidden",
        "hidden_external",
        "hidden_timer",
        "hidden_post_timer_min",
        "hidden_post_timer_max",
    ):
        print(key, describe([r[key] for r in rows]))
    slow = [r for r in rows if r["state"] >= 100]
    print("slow", len(slow), "of", len(rows))
    if slow:
        for key in (
            "state",
            "frame_gap",
            "outside",
            "page_ticks",
            "node_ticks",
            "hidden_timer",
            "hidden_post_timer_min",
        ):
            print("slow", key, describe([r[key] for r in slow]))
    print("longest", json.dumps(max(rows, key=lambda r: r["click"])))
    with (folder / "joined.json").open("x") as handle:
        json.dump(records, handle)


if __name__ == "__main__":
    assert __debug__
    report(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
