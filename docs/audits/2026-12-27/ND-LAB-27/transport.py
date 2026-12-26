"""Separate transport and overlapping CDP work in the existing text-wait traces."""

import sys
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2026-12-26" / "ND-LAB-25"))
from phases import intervals, lines, overlap, read  # noqa: E402


def summarize(path):
    py, node = [read(path / f"{name}.json") for name in ("python", "driver")]
    cases = [r for r in lines(path / "cycles.jsonl") if r["i"] >= 0 and r["fault"] == "ok"]
    assert len(cases) == 40
    wanted = {r["case"] for r in cases}
    commands = {r[0]: r for r in py["calls"]}
    clock = {r[0]: r for r in node["calls"]}
    rpc = node["cdp"]
    first = 0
    shapes = Counter()
    values = []
    for step in intervals(py, node):
        if step["case"] not in wanted or not 4 <= int(step["step"][1:]) <= 33:
            continue
        row = [0.0] * 4
        for key in range(step["first"], step["first"] + step["calls"]):
            _, name, s, _, t = commands[key]
            if key == step["first"] + step["calls"] - 1:
                assert name == "evaluateExpression"
                continue
            assert name == "waitForSelector"
            _, _, a, b = clock[key]
            while first < len(rpc) and rpc[first][3] <= a:
                first += 1
            active = []
            methods = []
            for j in range(first, len(rpc)):
                _, op, u, v = rpc[j]
                if u >= b:
                    break
                if v > a:
                    active.append((u, v))
                    methods.append(op)
            shapes[tuple(methods)] += 1
            busy = overlap(a, b, active)
            row[0] += t - s
            row[1] += t - s - (b - a)
            row[2] += b - a - busy
            row[3] += busy
        assert min(row) >= -0.001 and abs(sum(row[1:]) - row[0]) < 0.001
        values.append(row)
    assert len(values) == 1200 and shapes.total() >= 1200
    print(
        path.parent.name,
        path.name,
        shapes.total(),
        shapes.most_common(2),
        "p50",
        [round(median(x), 3) for x in zip(*values, strict=True)],
        "sum per save",
        [round(sum(x) / 40, 3) for x in zip(*values, strict=True)],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for arg in sys.argv[1:]:
        summarize(Path(arg))
