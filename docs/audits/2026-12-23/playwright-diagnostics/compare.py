"""Compare synthetic full regressions by pytest test, status and multiplicity."""

import argparse
import json
from collections import Counter
from pathlib import Path


def inventory(run_id):
    counts = Counter()
    selected = None
    with (Path("runs") / run_id / "run.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if event["kind"] == "collection.end":
                selected = event["selected"]
            if event["kind"] == "test.end":
                counts[event["test"], event["status"]] += 1
        assert event["kind"] == "run.end"
    assert selected == counts.total()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("added", type=int)
    args = parser.parse_args()
    base = inventory(args.before)
    current = inventory(args.after)
    extra = current - base
    print(
        "retained",
        (base & current).total(),
        "added",
        extra.total(),
        "missing",
        (base - current).total(),
    )
    by_module = Counter()
    for (name, status), count in extra.items():
        by_module[name.partition("::")[0], status] += count
    print(by_module)
    assert not base - current and extra.total() == args.added
    assert all(status == "passed" for name, status in extra)
