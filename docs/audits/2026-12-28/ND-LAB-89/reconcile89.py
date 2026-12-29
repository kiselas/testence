"""Count CDP method classes, validated timeout windows and observer matching failures."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

import review89 as review


def controls(root):
    path = root / "pairs/trace/p0-check"
    for i in range(4):
        events = review.read(path / f"gw{i}.json")
        if len(events) == 1:
            break
    ledger = path / "runs" / f"fresh-{path.name}" / f"run-gw{i}.jsonl"
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    (header,) = [e for e in rows if e["kind"] == "test.start"]
    case = header["test"].split("[")[-1][:-1]
    data = review.read(path / f"sample-{case}.json")
    assert len(data["wire"]) == len(events) == 1

    def verify():
        review.driver(
            data,
            altered,
            max(b[0] for b in data["bounds"]),
            min(b[1] for b in data["bounds"]),
            data["marks"],
        )

    altered = events
    verify()
    for damage in ("id", "strict", "status", "budget", "extra", "missing", "timer"):
        altered = deepcopy(events)
        if damage == "id":
            altered[0]["id"] += 1
        if damage == "strict":
            altered[0]["strict"] = False
        if damage == "status":
            altered[0]["error"] = True
        if damage == "budget":
            altered[0]["timeout"] = 200
        if damage == "extra":
            altered += events
        if damage == "missing":
            altered.clear()
        if damage == "timer":
            altered[0]["timers"].append(dict(requested=500, begin=altered[0]["start"]))
        try:
            verify()
        except AssertionError:
            print("rejected", damage)
        else:
            raise AssertionError(damage)


def check(root, sub, name, count):
    parent = root / sub / name
    report = review.read(parent / "report.json")
    for k, arm in enumerate(review.lab.ARMS):
        items = report["rows"][k]
        click = max(items, key=lambda r: r["click"])
        windows = []
        node = []
        delays = []
        for i in range(count):
            folder = parent / f"p{i}-{arm}"
            for j in range(4):
                worker = f"gw{j}"
                run = folder / "runs" / f"fresh-{folder.name}"
                events = [
                    json.loads(line)
                    for line in (run / f"run-{worker}.jsonl")
                    .read_text(encoding="utf-8")
                    .splitlines()
                ]
                (head,) = [e for e in events if e["kind"] == "test.start"]
                case = head["test"].split("[")[-1][:-1]
                row = items[i * 4 + sorted(review.lab.CASES).index(case)]
                assert row["case"] == case
                path = folder / f"sample-{case}.json"
                if not path.exists():
                    assert name == "trace" and arm == "base"
                    continue
                sample = review.read(path)
                actual = [c["window"] for c in sample["calls"]]
                expected = [100, 99, 101] if sub == "second" and k else [100, 100, 100]
                assert actual == expected[: len(actual)] and len(actual) == row["calls"]
                windows.extend(actual)
                if "driver" in row:
                    calls = review.read(folder / f"{worker}.json")
                    assert all(c["strict"] is True for c in calls)
                    for c in calls:
                        for t in c["timers"]:
                            assert t["requested"] == 20
                            if "end" in t and t["end"] <= c["end"]:
                                delays.append(t["end"] - t["begin"])
                        node.extend(r["method"] for r in c["calls"])
        print(
            name,
            arm,
            "click max",
            click["click"],
            "native",
            len(windows),
            "second",
            windows.count(99),
            "cdp",
            len(node),
            "functions",
            node.count("Runtime.callFunctionOn"),
            "complete timers",
            len(delays),
            round(median(delays), 2) if delays else None,
        )
        if name == "trace" and k:
            for offset in range(2):
                segment = [v for i, v in enumerate(items) if i // 4 % 2 == offset]
                plain = [v for i, v in enumerate(report["rows"][0]) if i // 4 % 2 == offset]
                print(
                    "order",
                    offset,
                    "paired hidden",
                    round(
                        median(
                            v["hidden"] - u["hidden"] for u, v in zip(plain, segment, strict=True)
                        ),
                        2,
                    ),
                    "minimum",
                    round(median(v["post_timer_min"] for v in segment), 2),
                )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    controls(root)
    for letter, groups in (
        ("pairs", dict(trace=4, late=2, early=2, load=2)),
        ("second", dict(candidate=4, confirm=2, tasks=2, regular=2)),
    ):
        for name, count in groups.items():
            check(root, letter, name, count)
