"""Audit order, payload equality and paired timings across two opposite runs."""

import argparse
import json
from pathlib import Path
from statistics import median

MODES = ("none", "shared", "rotating")


def audit(first, second, rounds):
    digests = {}
    groups = {mode: [] for mode in MODES}
    for path, reverse in ((first, False), (second, True)):
        rows = [
            json.loads(line)
            for line in (path / "summary.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert len(rows) == 6 * (rounds + 1)
        for i in range(-1, rounds):
            start = 6 * (i + 1)
            for k, mode in enumerate(MODES[i % 3 :] + MODES[: i % 3]):
                offset = start + 2 * k
                pair = rows[offset : offset + 2]
                if (i % 2 == 1) != reverse:
                    pair.reverse()
                for arm, row in zip(("old", "new"), pair, strict=True):
                    assert (row["arm"], row["pair"], row["mode"]) == (arm, i, mode)
                    assert (row["workers"], row["cases"], row["steps"]) == (4, 1000, 10)
                    assert row["events"] == (22000 if mode == "none" else 23000)
                    assert row["sha256"] == digests.setdefault(mode, row["sha256"])
                    assert row["seconds"] > 0
                if i >= 0:
                    groups[mode].append(pair)
    for mode, pairs in groups.items():
        for field in ("seconds", "first_decile_ms", "last_decile_ms"):
            a, b = ([pair[j][field] for pair in pairs] for j in (0, 1))
            delta = [x - y for x, y in zip(a, b, strict=True)]
            print(
                mode,
                field,
                *(
                    round(v, 5)
                    for v in (median(a), median(b), 100 * sum(delta) / sum(a), median(delta))
                ),
                sum(v > 0 for v in delta),
                len(delta),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--rounds", type=int, default=6)
    args = parser.parse_args()
    audit(args.first, args.second, args.rounds)
