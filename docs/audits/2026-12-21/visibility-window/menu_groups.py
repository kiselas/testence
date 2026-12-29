"""Group all matched timings by the audited menu targets, keeping the slowest steps."""

import json
import math
import statistics
import sys
from pathlib import Path

from nd_collection_review import join
from review import identity

from testence.metrics import load_run


def rows(suite, number, mode):
    run = f"nd058-{number}"
    events = load_run(suite / "runs" / run)
    path = suite / ".local" / "tmp" / f"{run}-text.jsonl"
    groups = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    join(groups, events, mode)
    steps = {
        (*identity(e), e["step"]): e["target"] or "" for e in events if e["kind"] == "step.start"
    }
    ends = [e for e in events if e["kind"] == "test.end"]
    result = {}
    for group, end in zip(groups, ends, strict=True):
        for item in group["samples"]:
            target = steps[(*identity(end), item["step"])]
            label = "other"
            if ".view-options" in target:
                label = "count"
            elif ".breadcrumbs .current-context" in target:
                label = "venue"
            key = (*identity(end)[:2], item["step"], label, item["status"], item["assertion"])
            assert key not in result
            result[key] = (item["ns"] / 1e6, item["reads"] == item["completed"])
    assert len(result) == 181
    return result


def describe(name, pairs):
    assert pairs
    print(name, len(pairs), "wins", sum(a[0] > b[0] for _, a, b in pairs), end=" ")
    for side in (1, 2):
        times = sorted(p[side][0] for p in pairs)
        values = [sum(times), statistics.median(times), times[math.ceil(0.95 * len(times)) - 1]]
        print(*[round(v, 2) for v in values], end=" ")
    print()


def main(suite, numbers):
    pooled = []
    for left, right in zip(numbers[::2], numbers[1::2], strict=True):
        old = rows(suite, left, "two")
        new = rows(suite, right, "combined")
        assert old.keys() == new.keys()
        pairs = [(k, old[k], new[k]) for k in old if k[4] == "ok"]
        assert len(pairs) == 180
        pooled.extend(pairs)
        print(left, right, "sum p50 p95 in ms")
        for label in ("count", "venue", "other"):
            describe(label, [p for p in pairs if p[0][3] == label])
        for pair in sorted(pairs, key=lambda p: p[2][0] - p[1][0], reverse=True)[:3]:
            print("largest increases", pair[0][2:4], round(pair[1][0], 2), round(pair[2][0], 2))
    describe("all successful", pooled)
    describe("plan", [p for p in pooled if p[0][5]])
    for label in ("count", "venue", "other"):
        describe("all " + label, [p for p in pooled if p[0][3] == label])
    describe("no expired probes in either", [p for p in pooled if p[1][1] and p[2][1]])
    describe("at least one expired probe", [p for p in pooled if not (p[1][1] and p[2][1])])


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
