"""Bound overlap of nested click timers without attributing CDP time to the host."""

import json
import sys
from collections import defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import median


def wall(event):
    return round(datetime.fromisoformat(event["ts"]).timestamp() * 1000)


def attempts(path):
    report = json.loads((path / "result.json").read_bytes())
    for i in range(4):
        worker = f"gw{i}"
        log = path / "runs" / report["id"] / f"run-{worker}.jsonl"
        groups = defaultdict(list)
        for event in map(json.loads, log.read_bytes().splitlines()):
            if event.get("proof_id") and not event.get("test"):
                assert event["kind"] == "note" and event.get("lifecycle_phase")
            elif event.get("proof_id"):
                groups[event["proof_id"]].append(event)
        for index, group in enumerate(groups.values()):
            (head,) = [e for e in group if e["kind"] == "test.start"]
            (record,) = [e["by_op"]["click"] for e in group if e["kind"] == "test.waits"]
            (page,) = [e for e in group if e.get("lifecycle_phase") == "page.create"]
            (goto,) = [e for e in group if e["kind"] == "step.end" and e["step"] == "s1"]
            begin, end = [
                e
                for e in group
                if e["kind"] in ("step.start", "step.end")
                and e.get("operation", {}).get("method") == "click"
            ]
            assert head["worker"] == worker and begin["step"] == end["step"] == "s2"
            assert record["n"] == record["outcomes"]["ok"]["n"] == 1
            click = record["ms"]
            assert click <= end["duration_ms"] + 0.1 and wall(end) - wall(begin) >= click - 2
            # The entire click fits between the two step timestamps. Trim
            # both ends to allow for wall clock and duration rounding.
            yield dict(
                name=path.name,
                worker=worker,
                variant=head["test"].split("[")[-1][:-1],
                first=index == 0,
                page=page["duration_ms"],
                goto=goto["duration_ms"],
                click=click,
                step=end["duration_ms"],
                begin=wall(begin),
                end=wall(end),
                latest=wall(end) - click + 2,
                earliest=wall(begin) + click - 2,
            )


def overlap(group):
    return max(0, min(r["earliest"] for r in group) - max(r["latest"] for r in group))


def report(root):
    data = []
    for i in range(6):
        for side in ("base", "new"):
            name = f"p{i}-{side}"
            batch = list(attempts(root / name))
            assert len(batch) == 22
            data.extend(batch)
            first = [r for r in batch if r["first"]]
            assert len(first) == 4
            print(
                name,
                "first",
                [r["click"] for r in first],
                "common",
                *[round(max(map(overlap, combinations(first, n))), 1) for n in (2, 3, 4)],
            )
    (root / "clicks.json").write_text(json.dumps(data))
    for flag in (True, False):
        rows = [r for r in data if r["first"] == flag]
        print(
            flag,
            len(rows),
            median(r["click"] for r in rows),
            sum(r["click"] >= 470 for r in rows),
            max(rows, key=lambda r: r["click"]),
        )


if __name__ == "__main__":
    assert __debug__
    report(Path(sys.argv[1]))
