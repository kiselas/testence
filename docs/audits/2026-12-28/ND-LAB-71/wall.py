"""Partition pytest wall time at the worker that emitted the final test.end."""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median


def stamp(event):
    return datetime.fromisoformat(event["ts"]).timestamp() * 1000


def partition(folder):
    data = json.loads((folder / "result.json").read_bytes())
    clock = data["clock"]
    start, stop = (clock[key + "_utc_ns"] / 1e6 for key in ["start", "exit"])
    assert abs(stop - start - clock["pytest_ms"]) < 10
    files = sorted((folder / "runs" / data["run_id"]).glob("run-gw*.jsonl"))
    assert len(files) == 4
    workers = [list(map(json.loads, path.read_bytes().splitlines())) for path in files]
    rows = max(workers, key=lambda w: max(stamp(e) for e in w if e["kind"] == "test.end"))
    begins = [e for e in rows if e["kind"] == "test.start"]
    ends = [e for e in rows if e["kind"] == "test.end"]
    assert len(begins) == len(ends) and all(e["status"] == "passed" for e in ends)
    active = stamp(ends[-1]) - stamp(begins[0])
    parts = Counter()
    for e in rows:
        kind = e["kind"]
        if (
            kind == "note"
            and not e.get("nested_in")
            and e.get("lifecycle_phase")
            in {"browser.worker_start", "context.fresh", "context.release", "auth"}
        ):
            parts[e["lifecycle_phase"]] += e["duration_ms"]
        if kind == "api.request":
            parts["api"] += e["duration_ms"]
        if kind == "step.end":
            parts[e["step"]] += e["duration_ms"]
    parts["other"] = active - sum(parts.values())
    parts["before"] = stamp(begins[0]) - start
    parts["after"] = stop - stamp(ends[-1])
    assert min(parts.values()) >= 0
    return dict(worker=rows[0]["worker"], count=len(ends), parts=parts)


def main(root):
    cells = {}
    deltas = []
    for i in range(6):
        old, new = names = [f"p{i}-{rev}" for rev in ("old", "new")]
        for name in names:
            cells[name] = partition(root / name)
        a, b = cells[old]["parts"], cells[new]["parts"]
        assert a.keys() == b.keys()
        deltas.append({k: round(b[k] - a[k], 1) for k in a})
        print(i, *[(cells[n]["worker"], cells[n]["count"]) for n in names], deltas[-1])
    for key in deltas[0]:
        print(
            key,
            *(
                round(median([cells[f"p{i}-{rev}"]["parts"][key] for i in range(6)]), 1)
                for rev in ("old", "new")
            ),
            round(median(row[key] for row in deltas), 1),
        )
    (root / "wall.json").write_text(json.dumps(cells))


if __name__ == "__main__":
    assert __debug__
    main(Path(sys.argv[1]))
