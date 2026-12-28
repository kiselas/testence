"""Report explicit response waits only, after validating the Save matrices."""

import json
import sys
from pathlib import Path
from statistics import median


def summarize(root, group, arm):
    waits = {"helper": [], "other": []}
    attempts = set()
    for i in range(4):
        folder = root / group / f"p{i}-{arm}"
        result = json.loads((folder / "result.json").read_bytes())
        path = folder / "runs" / result["id"]
        events = []
        for worker in range(4):
            with (path / f"run-gw{worker}.jsonl").open(encoding="utf-8") as src:
                for line in src:
                    row = json.loads(line)
                    if row["kind"] == "test.waits":
                        events.append(row)
        assert len(events) == result["attempts"]
        for event in events:
            key = i, event["test"]
            assert key not in attempts
            attempts.add(key)
            entry = event["by_op"].get("wait_for_response")
            helper = event["test"].endswith("[helper]")
            if not entry:
                assert not helper
                continue
            assert entry["n"] == 1
            assert entry["outcomes"] == {"ok": {"n": 1, "ms": entry["ms"]}}
            waits["helper" if helper else "other"].append(entry["ms"])
    for kind, durations in waits.items():
        total = 4 if kind == "helper" else len(attempts) - 4
        print(
            group,
            arm,
            kind,
            len(durations),
            "/",
            total,
            (min(durations), round(median(durations), 3), max(durations)) if durations else None,
            "over_50",
            sum(ms > 50 for ms in durations),
        )


if __name__ == "__main__":
    assert __debug__
    for name in ("valid", "all"):
        for side in ("base", "check"):
            summarize(Path(sys.argv[1]), name, side)
