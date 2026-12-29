"""Separate the interval before the first case using the existing event clocks."""

import json
import sys
from pathlib import Path
from statistics import median

from wall import stamp


def begin(path):
    with path.open("rb") as f:
        rows = [json.loads(next(f)) for _ in range(4)]
    assert [row["kind"] for row in rows] == [
        "run.start",
        "collection.start",
        "collection.end",
        "test.start",
    ]
    times = [stamp(row) for row in rows]
    assert times == sorted(times)
    return times


def cell(path, worker):
    data = json.loads((path / "result.json").read_bytes())
    logs = path / "runs" / data["run_id"]
    start = data["clock"]["start_utc_ns"] / 1e6
    with (logs / "run.jsonl").open("rb") as f:
        main = stamp(json.loads(next(f)))
    clocks = {f"gw{i}": begin(logs / f"run-gw{i}.jsonl") for i in range(4)}
    first = min(t[0] for t in clocks.values())
    # A worker can record test.start before another emits collection.end.
    owner, collecting, collected, case = clocks[worker]
    boundaries = [start, main, first, owner, collecting, collected, case]
    assert boundaries == sorted(boundaries)
    parts = [b - a for a, b in zip(boundaries, boundaries[1:])]
    return parts, [t[2] - t[1] for t in clocks.values()]


def main(root):
    wall = json.loads((root / "wall.json").read_bytes())
    phases = {}
    spans = []
    for name, row in wall.items():
        phases[name], collect = cell(root / name, row["worker"])
        assert abs(sum(phases[name]) - row["parts"]["before"]) < 0.01
        spans.extend(collect)
    changes = []
    for i in range(6):
        a, b = [phases[f"p{i}-{rev}"] for rev in ("old", "new")]
        changes.append([round(y - x, 1) for x, y in zip(a, b, strict=True)])
        print(i, changes[-1])
    print("median", [round(median(v), 1) for v in zip(*phases.values(), strict=True)])
    print("collection", len(spans), min(spans), median(spans), max(spans))
    (root / "startup.json").write_text(json.dumps(phases))


if __name__ == "__main__":
    assert __debug__
    main(Path(sys.argv[1]))
