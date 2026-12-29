"""Show individual RPC lifetimes across poll boundaries without summing concurrent work."""

import sys
from pathlib import Path

from intervals import phases


def split(node, first, count):
    commands = node["calls"][first : first + count]
    begin, end = commands[0][2], commands[-1][3]
    overlapping = [r for r in node["cdp"] if r[2] < end and r[3] > begin]
    result = []
    for key, op, start, stop in overlapping:
        pieces = [
            (i, min(stop, b) - max(start, a)) for i, _, a, b in commands if a < stop and b > start
        ]
        if pieces:
            result.append((key, op, start - begin, stop - begin, pieces))
    occupied = sum(
        phases.overlap(a, b, [(r[2], r[3]) for r in overlapping]) for _, _, a, b in commands
    )
    return result, occupied


def report(path):
    py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
    measured = {
        c["case"] for c in phases.lines(path / "cycles.jsonl") if c["i"] >= 0 and c["fault"] == "ok"
    }
    index = {x[0]: i for i, x in enumerate(node["calls"])}
    for t in phases.intervals(py, node):
        if t["case"] not in measured or t["wall"] < 300 or not 4 <= int(t["step"][1:]) <= 33:
            continue
        i = index[t["first"]]
        commands = node["calls"][i : i + t["calls"]]
        rows, total = split(node, i, t["calls"])
        assert abs(total - t["cdp"]) < 0.001
        print(
            path.name,
            t["case"],
            t["step"],
            "wall, outside, pipe, node, active",
            *[
                round(x, 3)
                for x in (t["wall"], t["outside"], t["pre"] + t["post"], t["node"], total)
            ],
        )
        print("commands", [(ident, method, round(b - a, 2)) for ident, method, a, b in commands])
        for key, op, x, y, pieces in rows:
            if y - x > 50:
                print(
                    "rpc",
                    key,
                    op,
                    round(x, 2),
                    round(y, 2),
                    round(y - x, 2),
                    [(j, round(ms, 2)) for j, ms in pieces],
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    control = dict(
        calls=[[1, "wait", 1, 5], [2, "wait", 8, 15], [3, "read", 15, 17]],
        cdp=[
            [8, "prior", 0, 3],
            [9, "late", 2, 13],
            [10, "concurrent", 8, 12],
            [11, "next", 14, 18],
        ],
    )
    spans, active = split(control, 0, 2)
    assert (
        active == 10
        and spans[1] == (9, "late", 1, 12, [(1, 3), (2, 5)])
        and spans[-1][-1] == [(2, 1)]
    )
    for name in sys.argv[1:]:
        report(Path(name))
