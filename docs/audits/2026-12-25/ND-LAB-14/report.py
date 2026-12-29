"""Summarize timings without removing long samples."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median, quantiles


def p95(items):
    return quantiles(items, n=20, method="inclusive")[-1]


def report(label, pairs, key):
    assert pairs
    a, b = zip(*((left[key], right[key]) for left, right in pairs), strict=True)
    stats = {}
    for name, fn in [("p50", median), ("p95", p95), ("total", sum)]:
        stats[name] = [round(fn(x), 2) for x in (a, b)]
    calls = [list(w for pair in pairs for w in pair[arm]["windows"]) for arm in (0, 1)]
    print(
        json.dumps(
            dict(
                case=label,
                metric=key,
                n=len(a),
                wins=sum(y < x for x, y in zip(a, b, strict=True)),
                saving=round(100 * (1 - sum(b) / sum(a)), 2),
                calls=list(map(len, calls)),
                timeouts=[sum(w[1] == "timeout" for w in arr) for arr in calls],
                **stats,
            )
        )
    )


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def check_bindings(path, reverse):
    expected = []
    shapes = ("list", "record", "report")
    for size in (1000, 100, 1) if reverse else (1, 100, 1000):
        for i in range(-1, 12):
            first = (i + reverse) % 2
            for shape in shapes[i % 3 :] + shapes[: i % 3]:
                for arm in (first, 1 - first):
                    expected.append((f"{size}-{shape}-{i}-{arm}", "order", "title", "ui", "passed"))
    actual = [
        (e["test"], e["claim_id"], e["assertion_id"], e["oracle_kind"], e["outcome"])
        for e in lines(path)
        if e["kind"] == "assertion"
    ]
    assert actual == expected, f"missing, reordered or invalid UI assertion in {path}"


def timings(root):
    for name in ("pairA", "pairB"):
        check_bindings(root / name / "repeated/run.jsonl", name == "pairB")
    for size in (1, 100, 1000):
        runs = [json.loads((root / key / f"{size}.json").read_text()) for key in ("pairA", "pairB")]
        pairs = [
            row for run in runs for shape in ("list", "record", "report") for row in run[shape]
        ]
        assert len(pairs) == 72
        for key in ("result", "cycle", "follow"):
            report(f"goto/{size}", pairs, key)
    refresh = [row for name in ("refreshA", "refreshB") for row in lines(root / f"{name}.jsonl")]
    for size in (50, 1000):
        pairs = [r["arms"] for r in refresh if r["size"] == size]
        assert len(pairs) == 24
        for key in ("ms", "task"):
            report(f"refresh/{size}", pairs, key)
    delays = lines(root / "delay.jsonl")
    for size in (1, 1000):
        for lag in (0, 10, 20, 60):
            pairs = [r["arms"] for r in delays if r["size"] == size and r["delay"] == lag]
            assert len(pairs) == 10
            report(f"delay/{size}/{lag}", pairs, "ms")


def meter(root, names):
    phases = ("python", "pipe", "node", "browser")
    rows = [
        dict(row, series=name)
        for name in names
        for row in lines(root / name / "samples.jsonl")
        if row["i"] >= 0
    ]
    assert len({(r["series"], r["id"]) for r in rows}) == len(rows)
    assert all(r["calls"] == 1 for r in rows)
    label = "+".join(names)
    for field in ("wall", *phases, "gc"):
        print(json.dumps(dict(maximum=field, sample=max(rows, key=lambda r: r[field]))))
    for size in (1, 50, 1000):
        group = [r for r in rows if r["size"] == size]
        fields = ["wall", *phases, "gc"]
        if "task" in group[0]:
            fields.append("task")
        summary = {
            k: [round(fn([r[k] for r in group]), 3) for fn in (median, p95, max)] for k in fields
        }
        counts = Counter(max(phases, key=r.get) for r in group if r["wall"] > 100)
        print(json.dumps(dict(case=f"{label}/{size}", n=len(group), over100=counts, **summary)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--meter", nargs="+")
    args = parser.parse_args()
    if args.meter:
        meter(args.root, args.meter)
    else:
        timings(args.root)
