"""Join each preview to the intended command, its stack, transport and evidence."""

import runpy
import sys
from bisect import bisect_left
from copy import deepcopy
from pathlib import Path
from statistics import median

from snapshots import HERE, checks

phases = checks.phases
receipt = runpy.run_path(str(HERE.parent / "ND-LAB-32/summarize.py"))["read"]


def verify(py, node, plan):
    phases.align(py, node)
    starts = [r[2] for r in py["calls"]]
    assert starts == sorted(starts)
    groups = {}
    last = 0
    for (case, step, end_method), a, b in zip(
        plan, py["steps"][::2], py["steps"][1::2], strict=True
    ):
        assert a[:3] == [case, step, "step.start"] and b[:3] == [case, step, "step.end"]
        assert last <= a[3] <= a[4] < b[3] <= b[4]
        last = b[4]
        i, j = (bisect_left(starts, t) for t in (a[4], b[3]))
        assert i < j and all(s <= f <= t <= b[3] for _, _, s, f, t in py["calls"][i:j])
        methods = [row[1] for row in py["calls"][i:j]]
        groups[case, step] = (i, j)
        if step == "s1":
            assert methods == ["goto"]
        elif step == "s2":
            assert methods == ["fill", "evalOnSelectorAll"]
        elif step == "s34":
            assert methods == ["click", "getAttribute"]
        else:
            assert len(methods) >= 2 and methods[-1] == end_method
            assert all(m == "waitForSelector" for m in methods[:-1])
    return groups


def command_plan(py, node, cases, reverse, isolated):
    plan = []
    for row in cases:
        variant = row["arm"] ^ reverse
        assert variant == row["variant"]
        for k in range(1, 36):
            scan = variant and isolated or k == 35 and row["fault"] == "wrong-ui"
            plan.append((row["case"], f"s{k}", "getAttribute" if scan else "evaluateExpression"))
    groups = verify(py, node, plan)
    for step, offset, other in (
        ("s2", 0, "evaluateExpression"),
        ("s34", 0, "fetch"),
        ("s33", 0, "getAttribute"),
        ("s33", -1, "waitForSelector"),
        ("s35", 0, "fetch"),
        ("s4", -1, None),
    ):
        left, right = deepcopy(py), deepcopy(node)
        i, j = groups["ok-0-0-1", step]
        k = i if offset == 0 else j - 1
        if other is None:
            other = (
                "getAttribute"
                if left["calls"][k][1] == "evaluateExpression"
                else "evaluateExpression"
            )
        left["calls"][k][1] = right["calls"][k][1] = other
        phases.align(left, right)
        try:
            verify(left, right, plan)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {step} {other}")
    print("verified", len(groups), "steps, 6 paired changes rejected")
    return groups


def analyze(path, size, reverse, isolated):
    proof, batch = receipt(path, size, reverse)
    py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
    phases.controls(path)
    steps = phases.analyze(path)
    assert len(steps) == 1680
    cases = phases.lines(path / "cycles.jsonl")
    groups = command_plan(py, node, cases, reverse, isolated)
    spans = sorted(phases.read(path / "spans.json"), key=lambda x: x[1])
    starts = [r[1] for r in spans]
    marks = []
    costs = {}
    for (case, step), (_, j) in groups.items():
        if not 4 <= int(step[1:]) <= 33:
            continue
        _, _, s, _, t = py["calls"][j - 1]
        prev = py["calls"][j - 2][4]
        selected = spans[bisect_left(starts, prev) : bisect_left(starts, s)]

        def parts(method):
            return [(a, b) for name, a, b in selected if name == method]

        ((u, v),) = parts("_capture_stack_trace")
        ((x, y),) = parts("extract_stack")
        ((m, n),) = parts("_attach_api_call_information")
        lookups = parts("checkcache")
        assert prev <= u <= v <= x <= y <= m <= n <= s < t
        assert all(x <= a <= b <= y for a, b in lookups)
        marks.extend([[case, step, "step.start", u, u], [case, step, "step.end", t, t]])
        costs[case, step] = dict(
            stack=v - u + y - x + n - m, lookups=len(lookups), files=sum(b - a for a, b in lookups)
        )
    assert len(costs) == 1440
    for t in phases.intervals(dict(py, steps=marks), node):
        name = t["case"], t["step"]
        assert t["calls"] == 1 and t["first"] == py["calls"][groups[name][1] - 1][0]
        costs[name].update(wall=t["wall"], cdp=t["cdp"], node=t["node"], pipe=t["pre"] + t["post"])
    for row in batch:
        values = [costs[row["case"], f"s{k}"] for k in range(4, 34)]
        for field in values[0]:
            row[field] = sum(v[field] for v in values)
    return proof, batch


def report(rows):
    a, b = ([r for r in rows if r["variant"] == v] for v in (0, 1))
    assert all(x["case"][:-1] == y["case"][:-1] for x, y in zip(a, b, strict=True))
    for key in ("lookups", "files", "stack", "pipe", "node", "cdp", "wall", "checks", "cycle"):
        x, y = ([r[key] for r in group] for group in (a, b))
        diff = [q - p for p, q in zip(x, y, strict=True)]
        print(
            "diff",
            key,
            len(x),
            checks.summary(x),
            checks.summary(y),
            round(median(diff), 3),
            sum(d < 0 for d in diff),
            round(100 * (sum(y) / sum(x) - 1), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    prefix = sys.argv[2]
    for size in (2, 100):
        records = []
        proof = None
        for reverse in (0, 1):
            path = root / f"{prefix}{size}-{reverse}Wire"
            current, rows = analyze(path, size, reverse, prefix == "scan")
            if proof is not None:
                assert current == proof
            proof = current
            records.extend(rows)
        print("identical", size, len(proof), "records")
        report(records)
