"""Partition wall time using one worker per run. Never sum parallel workers."""

import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from series77 import base


def ms(e):
    return round(datetime.fromisoformat(e["ts"]).timestamp() * 1000)


def clock(path):
    session = path / "runs" / f"session-{path.name}"
    groups = defaultdict(list)
    for events in base.attempts(session):
        groups[events[0]["worker"]].append(events)
    assert len(groups) == 4 and sum(map(len, groups.values())) == 32
    # The worker finishing the last test may differ across runs.
    worker = max(groups, key=lambda w: ms(groups[w][-1][-1]))
    data = base.read(path / "result.json")["clock"]
    start = data["start_utc_ns"] / 1e6
    end = data["exit_utc_ns"] / 1e6
    assert abs(end - start - data["pytest_ms"]) < 1
    before = ms(groups[worker][0][0]) - start
    previous = ms(groups[worker][0][0])
    after = end - ms(groups[worker][-1][-1])
    assert before >= 0 and after >= 0
    setup = rest = ui = both = gaps = 0
    for events in groups[worker]:
        a = ms(events[0])
        b = ms(events[-1])
        starts = [ms(e) for e in events if e["kind"] == "step.start"]
        ends = [ms(e) for e in events if e["kind"] == "step.end"]
        assert len(starts) == len(ends) == 6
        assert previous <= a <= starts[0] <= starts[3] <= ends[4] <= ends[5] <= b
        gaps += a - previous
        setup += starts[0] - a
        rest += b - ends[5]
        both += ends[4] - starts[3]
        ui += ends[5] - starts[0] - (ends[4] - starts[3])
        previous = b
    result = dict(before=before, setup=setup, s45=both, other=ui, rest=rest, gaps=gaps, after=after)
    assert abs(sum(result.values()) - data["pytest_ms"]) < 1
    return dict(result, worker=worker, attempts=len(groups[worker]), pytest=data["pytest_ms"])


def report(root):
    for size in ("small", "large"):
        folder = root / ("stock-" + size + "-ab")
        rows = {name: clock(folder / name) for name in base.read(folder / "times.json")["results"]}
        (folder / "elapsed.json").write_text(json.dumps(rows))
        for name, value in rows.items():
            print(size, name, value["worker"], value["attempts"])
        for key in ("before", "setup", "s45", "other", "rest", "gaps", "after", "pytest"):
            diffs = [rows[f"p{i}-candidate"][key] - rows[f"p{i}-base"][key] for i in range(4)]
            print(
                size,
                key,
                [round(v, 1) for v in diffs],
                round(median(diffs), 1),
                round(sum(diffs), 1),
            )


if __name__ == "__main__":
    assert __debug__
    report(Path(sys.argv[1]).resolve())
