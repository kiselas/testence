"""Compare first and subsequent orders without attaching a browser observer."""

import json
import math
import sys
from pathlib import Path
from statistics import median


def collect(file):
    rows = list(map(json.loads, file.read_bytes().splitlines()))
    assert rows[0]["fingerprint"]["browser_channel"] == "chromium-headless-shell"
    assert rows[0]["fingerprint"]["debug_port"] == 0
    starts = [row for row in rows if row["kind"] == "test.start"]
    ends = [row for row in rows if row["kind"] == "test.end"]
    assert starts and len(starts) == len(ends)
    for n, (begin, end) in enumerate(zip(starts, ends, strict=True)):
        assert end["status"] == "passed"
        steps = [
            row
            for row in rows
            if row["kind"] == "step.end" and begin["seq"] < row["seq"] < end["seq"]
        ]
        assert [s["step"] for s in steps] == [f"s{i}" for i in range(1, 7)]
        assert all(s["proof_id"] == begin["proof_id"] == end["proof_id"] for s in steps)
        assert all(s["status"] == "ok" for s in steps)
        assert steps[3]["operation"]["method"] == "click"
        for step in steps:
            yield n == 0, step


def report(root):
    samples = []
    for mode in ("plain", "plan"):
        for i in range(4):
            for arm in ("old", "new"):
                name = f"p{i}-{arm}"
                folder = root / mode / name / "runs" / f"session-{name}"
                files = list(folder.glob("run-gw*.jsonl"))
                assert len(files) == 4
                cell = [(first, row) for file in files for first, row in collect(file)]
                assert len(cell) == 32 * 6 and len({row["proof_id"] for _, row in cell}) == 32
                samples.extend((mode, first, row) for first, row in cell)
    for first, count in [(True, 64), (False, 448)]:
        for i in range(1, 7):
            rows = [(m, r) for m, f, r in samples if f == first and r["step"] == f"s{i}"]
            durations = sorted(r["duration_ms"] for _, r in rows)
            assert len(durations) == count
            mode, slow = max(rows, key=lambda pair: pair[1]["duration_ms"])
            print(
                "first" if first else "later",
                slow["step"],
                count,
                round(median(durations), 2),
                durations[math.ceil(0.95 * count) - 1],
                durations[-1],
                sum(x >= 300 for x in durations),
                sum(x >= 470 for x in durations),
                mode,
                slow["run"],
                slow["worker"],
                slow["test"],
                slow["seq"],
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report(Path(sys.argv[1]))
