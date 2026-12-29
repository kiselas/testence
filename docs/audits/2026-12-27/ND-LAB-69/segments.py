"""Partition complete process deltas around the first and last relevant field step."""

import json
import sys
from datetime import datetime
from pathlib import Path
from statistics import median


def timestamp(e):
    return round(datetime.fromisoformat(e["ts"].replace("Z", "+00:00")).timestamp() * 1000)


def split(root, name, process):
    path = root / name
    clock = json.loads((path / "result.json").read_bytes())["clock"]
    start, stop = (clock[k + "_utc_ns"] / 1e6 for k in ("start", "exit"))
    assert abs(stop - start - clock["pytest_ms"]) < 50
    workers = {}
    for i in range(4):
        rows = [
            json.loads(line)
            for line in (path / f"runs/session-{name}/run-gw{i}.jsonl").read_bytes().splitlines()
        ]
        steps = [e for e in rows if e["kind"] == "step.end" and e["step"] in ("s3", "s6")]
        assert steps and all(e["status"] == "ok" for e in steps)
        assert [e["step"] for e in steps] == ["s3", "s6"] * (len(steps) // 2)
        first = next(e for e in rows if e["kind"] == "step.start" and e["step"] == "s3")
        last = [e for e in rows if e["kind"] == "test.end"][-1]
        assert start < timestamp(first) < timestamp(last) < stop
        workers[i] = dict(
            first=timestamp(first),
            last=timestamp(last),
            field=sum(e["duration_ms"] for e in steps),
            n=len(steps) // 2,
        )
    assert sum(w["n"] for w in workers.values()) == 32
    final = max(workers.values(), key=lambda w: w["last"])
    before = min(w["first"] for w in workers.values()) - start
    after = stop - final["last"]
    return dict(
        total=process,
        outside=process - (stop - start),
        before=before,
        active=stop - start - before - after,
        after=after,
        fields=sum(w["field"] for w in workers.values()),
        last_fields=final["field"],
        last_n=final["n"],
    )


def report(root):
    times = json.loads((root / "times.json").read_bytes())
    deltas = []
    for i in range(6):
        keys = [f"p{i}-{rev}" for rev in ("old", "new")]
        a, b = [split(root, k, times[k] * 1000) for k in keys]
        diff = {k: round(b[k] - a[k], 2) for k in a}
        assert (
            abs(diff["total"] - sum(diff[k] for k in ("outside", "before", "active", "after")))
            < 0.05
        )
        print(i, diff)
        deltas.append(diff)
    print("median", {k: round(median(r[k] for r in deltas), 2) for k in deltas[0]})
    (root / "segments.json").write_text(json.dumps(deltas))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report(Path(sys.argv[1]))
