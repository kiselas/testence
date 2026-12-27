"""Reject matching Python and driver traces if both contradict the UI step."""

import sys
from bisect import bisect_left
from copy import deepcopy
from pathlib import Path

from intervals import phases


def verify(py, node, plan):
    phases.align(py, node)
    starts = [row[2] for row in py["calls"]]
    assert starts == sorted(starts)
    groups = {}
    last = 0
    for (case, step), a, b in zip(plan, py["steps"][::2], py["steps"][1::2], strict=True):
        assert a[:3] == [case, step, "step.start"] and b[:3] == [case, step, "step.end"]
        assert last <= a[3] <= a[4] < b[3] <= b[4]
        last = b[4]
        i, j = bisect_left(starts, a[4]), bisect_left(starts, b[3])
        assert i < j and all(s <= f <= t <= b[3] for _, _, s, f, t in py["calls"][i:j])
        methods = [row[1] for row in py["calls"][i:j]]
        groups[case, step] = i, j
        if step == "s1":
            assert methods == ["goto"]
        elif step == "s2":
            assert methods == ["fill", "evalOnSelectorAll"]
        elif step == "s34":
            assert methods == ["click", "getAttribute"]
        else:
            tail = (
                "getAttribute"
                if step == "s35" and case.startswith("wrong-ui-")
                else "evaluateExpression"
            )
            assert len(methods) >= 2 and methods[-1] == tail
            assert all(m == "waitForSelector" for m in methods[:-1])
    return groups


def challenge(path):
    py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
    cases = [r["case"] for r in phases.lines(path / "cycles.jsonl")]
    assert len(set(cases)) == len(cases) == 48
    plan = [(case, f"s{i}") for case in cases for i in range(1, 36)]
    groups = verify(py, node, plan)
    for step, offset, other in (
        ("s2", 0, "evaluateExpression"),
        ("s34", 0, "fetch"),
        ("s33", 0, "getAttribute"),
        ("s33", -1, "waitForSelector"),
        ("s35", 0, "fetch"),
    ):
        left, right = deepcopy(py), deepcopy(node)
        i, j = groups["ok-0-0-1", step]
        k = i if offset == 0 else j - 1
        left["calls"][k][1] = right["calls"][k][1] = other
        phases.align(left, right)
        try:
            verify(left, right, plan)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {step} {other}")
    print(path.name, len(groups), "steps, rejected 5 paired method changes")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for folder in sys.argv[1:]:
        challenge(Path(folder))
