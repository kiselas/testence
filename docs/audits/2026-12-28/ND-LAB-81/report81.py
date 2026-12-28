"""Report first and subsequent Save clicks separately and bound concurrent stalls."""

import json
import sys
from itertools import combinations
from pathlib import Path
from statistics import median

from trace81 import HERE, measure, records

sys.path.insert(0, str(HERE.parent / "ND-LAB-80"))
from series80 import review, run  # noqa: E402
from tails80 import attempts, wall  # noqa: E402


def inspect(path):
    data = run.check(path, "full")
    run.review(path, data)
    times = {}
    for e in run.read_raw_run(path / "runs" / data["id"]):
        if e["kind"] in ("step.start", "step.end"):
            name = e["test"].split("[")[-1][:-1]
            record = times.setdefault((name, e["worker"]), {})
            key = e["kind"], e["step"]
            assert key not in record
            record[key] = e
    rows = list(attempts(path))
    assert len(rows) == len(times) == 22
    instrumented = path.name.endswith("-new")
    for item in rows:
        record = times.pop((item["variant"], item["worker"]))
        begin = record["step.start", "s1"]
        end = record["step.end", "s3"]
        assert end["operation"]["method"] == "expect_text" and end["status"] == "ok"
        assert wall(begin) <= item["begin"] <= item["end"] <= wall(end)
        item.update(
            probe=instrumented,
            visible=end["duration_ms"],
            path_ms=wall(end) - wall(begin),
        )
    for i in range(4):
        worker = f"gw{i}"
        subset = [r for r in rows if r["worker"] == worker]
        assert [r["first"] for r in subset] == [True] + [False] * (len(subset) - 1)
        if not instrumented:
            assert not (path / worker).exists()
            continue
        for item, timing in zip(subset, measure(*records(path, worker)), strict=True):
            assert timing["rpc"] <= item["click"] + 0.1
            phases = ("pre", "lookup", "to_state", "state", "to_mouse", "after")
            assert abs(sum(timing[k] for k in phases) - timing["node"]) < 0.001
            item.update(timing)
    return rows


def shared(group, key):
    return max(0, min(r[key + "_hi"] for r in group) - max(r[key + "_lo"] for r in group))


def report(root, pilot):
    if not pilot:
        review(root)
    rows = []
    for path in sorted(root.glob("p*-*/result.json")):
        batch = inspect(path.parent)
        rows.extend(batch)
        first = [r for r in batch if r["first"]]
        if first[0]["probe"]:
            for key in ("state", "frame"):
                print(
                    path.parent.name,
                    key,
                    "shared by 2,3,4",
                    *[
                        round(max(shared(g, key) for g in combinations(first, n)), 2)
                        for n in (2, 3, 4)
                    ],
                )
    assert len(rows) == (22 if pilot else 264)
    (root / "trace.json").write_text(json.dumps(rows, indent=2))
    for probe in [True] if pilot else [False, True]:
        for first in (True, False):
            group = [r for r in rows if r["probe"] == probe and r["first"] == first]
            print(
                "probe",
                probe,
                "first",
                first,
                len(group),
                ">=470",
                sum(r["click"] >= 470 for r in group),
            )
            keys = ["page", "goto", "click", "step", "visible", "path_ms"]
            if probe:
                keys += [
                    "rpc",
                    "outside",
                    "driver",
                    "cdp",
                    "pre",
                    "lookup",
                    "to_state",
                    "state",
                    "to_mouse",
                    "after",
                    "frame_gap",
                    "node_error",
                    "page_error",
                ]
            for key in keys:
                vals = [r[key] for r in group]
                print(key, round(median(vals), 3), round(max(vals), 3))
            if probe:
                slow = [r for r in group if r["state"] >= 100]
                print(
                    "state >=100",
                    len(slow),
                    "frame gap >=100",
                    sum(r["frame_gap"] >= 100 for r in slow),
                    "both timers",
                    sum(bool(r["node_ticks"] and r["page_ticks"]) for r in slow),
                )
            print("slowest", max(group, key=lambda x: x["click"]))


if __name__ == "__main__":
    assert __debug__ and sys.argv[2] in ("pilot", "review")
    report(Path(sys.argv[1]).resolve(), sys.argv[2] == "pilot")
