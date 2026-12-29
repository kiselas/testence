"""Partition only the last worker's wall time. Compare the same eight step intervals."""

import json
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

from trace82 import read


def ms(e):
    return round(datetime.fromisoformat(e["ts"]).timestamp() * 1000)


def elapsed(path):
    data = read(path / "result.json")
    clock = data["clock"]
    session = path / "runs" / data["run_id"]
    groups = {}
    for i in range(4):
        rows = [
            json.loads(line) for line in (session / f"run-gw{i}.jsonl").read_bytes().splitlines()
        ]
        groups[i] = [
            r for r in rows if r["kind"] in ("test.start", "test.end", "step.start", "step.end")
        ]
    worker = max(groups, key=lambda i: ms(groups[i][-1]))
    rows = groups[worker]
    start = clock["start_utc_ns"] / 1e6
    end = clock["exit_utc_ns"] / 1e6
    prev = ms(rows[0])
    out = dict(
        before=prev - start,
        setup=0,
        nav=0,
        first=0,
        other=0,
        rest=0,
        gap=0,
        after=end - ms(rows[-1]),
    )
    assert len(rows) % 18 == 0
    for i in range(0, len(rows), 18):
        batch = rows[i : i + 18]
        assert [r["kind"] for r in batch] == ["test.start"] + ["step.start", "step.end"] * 8 + [
            "test.end"
        ]
        assert len({r["proof_id"] for r in batch}) == 1
        edges = list(map(ms, batch))
        assert [prev, *edges] == sorted([prev, *edges])
        out["gap"] += edges[0] - prev
        out["setup"] += edges[1] - edges[0]
        out["rest"] += edges[-1] - edges[-2]
        nav = (edges[2] - edges[1]) + (edges[6] - edges[5])
        first = (edges[4] - edges[3]) + (edges[8] - edges[7])
        out["nav"] += nav
        out["first"] += first
        out["other"] += edges[-2] - edges[1] - nav - first
        prev = edges[-1]
    assert min(out.values()) >= 0 and abs(sum(out.values()) - clock["pytest_ms"]) < 1
    return dict(out, pytest=clock["pytest_ms"], worker=worker, attempts=len(rows) // 18)


if __name__ == "__main__":
    assert __debug__
    for size in ("small", "large"):
        folder = Path(sys.argv[1]) / f"stock-{size}"
        pairs = [(elapsed(folder / f"p{i}-base"), elapsed(folder / f"p{i}-scan")) for i in range(4)]
        (folder / "elapsed.json").write_text(json.dumps(pairs))
        for key in (
            "before",
            "setup",
            "nav",
            "first",
            "other",
            "rest",
            "gap",
            "after",
            "pytest",
            "attempts",
        ):
            delta = [round(y[key] - x[key], 2) for x, y in pairs]
            print(size, key, delta, median(delta), round(sum(delta), 2))
