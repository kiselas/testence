"""Require complete, opposite-order synthetic pairs before pooling their timings."""

import json
import sys
from pathlib import Path

from dish_replay import MODES, SHIFT, schedule
from dish_review import show


def compare(rows, times, modes):
    expected = {(index, replace) for index in range(len(times)) for replace in (False, True)}
    seen = set()
    for r in rows:
        key = (r["index"], r["replace"])
        assert key in expected and key not in seen
        seen.add(key)
        assert r["ms"] == times[key[0]] and r["first"] in modes
        assert set(r) == {"index", "replace", "ms", "first", *modes}
        for arm in modes:
            total, until, lag, err, phase, lo, hi = r[arm]
            assert 0 < total < 1500 and 0 < err <= 5 and 0 <= lo <= lag <= hi <= total
            assert abs(total - until - lag) < 1e-4 and until >= 0
            assert phase in ("ready", "delayed", "boundary")
    assert seen == expected


def pair(root, tag, times, modes=MODES):
    groups = []
    for i in range(2):
        lines = (root / f"synth-{tag}-{i}.jsonl").read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines]
        compare(rows, times, modes)
        groups.append(rows)
    a, b = groups
    assert [r["index"] for r in a] == [r["index"] for r in reversed(b)]
    order = {(r["index"], r["replace"]): r["first"] for r in a}
    assert all(r["first"] != order[r["index"], r["replace"]] for r in b)
    return a + b


def main(root, suite, tags, numbers):
    times = schedule(suite, numbers)
    for tag in tags:
        modes = SHIFT if tag == "d" else MODES
        rows = pair(root, tag, times, modes)
        for label, group in (
            ("all", rows),
            ("ready", [r for r in rows if r["ms"] == 0]),
            ("delayed", [r for r in rows if r["ms"] > 0]),
            ("replaced", [r for r in rows if r["ms"] > 0 and r["replace"]]),
            ("edge", [r for r in rows if 101 <= r["ms"] <= 105]),
            ("later", [r for r in rows if r["ms"] > 105]),
        ):
            print(tag, label, "wins", sum(r[modes[0]][0] > r[modes[1]][0] for r in group))
            for arm in modes:
                show(arm, [r[arm] for r in group])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4:])
