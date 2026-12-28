"""Combine both orders of the four-arm experiment without dropping slow samples."""

import json
import statistics
import sys
from pathlib import Path


def summarize(root):
    arms = ("base", "cached", "guard", "both")
    rows = {name: [] for name in arms}
    seen = set()
    for label in ("b", "c"):
        sample = root / f"pairs279{label}" / "summary.jsonl"
        events = [json.loads(line) for line in sample.read_text(encoding="utf-8").splitlines()]
        assert len(events) == 36
        for offset in range(9):
            i = offset - 1
            order = arms[i % 4 :] + arms[: i % 4]
            if (i >= 4) != (label == "c"):
                order = order[::-1]
            group = events[4 * offset : 4 * offset + 4]
            assert tuple(e["arm"] for e in group) == order
            for event in group:
                assert event["pair"] == i and event["run"] not in seen
                seen.add(event["run"])
                if i >= 0:
                    rows[event["arm"]].append(event["times"])
    for left, right in (
        ("base", "cached"),
        ("guard", "both"),
        ("base", "both"),
        ("cached", "both"),
    ):
        for field in ("process", "contracts", "finish"):
            before, after = ([row[field] for row in rows[arm]] for arm in (left, right))
            assert len(before) == len(after) == 16 and min(before + after) > 0
            deltas = [a - b for a, b in zip(before, after, strict=True)]
            print(
                left,
                right,
                field,
                *(
                    round(x, 3)
                    for x in (
                        statistics.median(before),
                        statistics.median(after),
                        100 * sum(deltas) / sum(before),
                        statistics.median(deltas),
                    )
                ),
                sum(x > 0 for x in deltas),
            )


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
