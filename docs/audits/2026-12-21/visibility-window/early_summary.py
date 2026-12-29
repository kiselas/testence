"""Report pooled time, work and p95 using only the paired synthetic samples."""

import argparse
import json
import math
from pathlib import Path


def summarize(root, letters, names):
    rows = []
    for rev, letter in enumerate(letters):
        part = [
            json.loads(line) for line in (root / f"early-{letter}.jsonl").read_text().splitlines()
        ]
        assert all(r["reverse"] == rev for r in part)
        rows.extend(part)
    sizes = (1, 1000) if letters == "ab" else (1, 50, 1000)
    blocks = 3 if letters in ("ab", "cd") else 4
    slots = 12 if letters == "ab" else 15
    keys = {(r["reverse"], r["size"], r["block"], r["slot"], r["name"]) for r in rows}
    assert len(rows) == len(keys)
    assert keys == {
        (reverse, size, block, slot, name)
        for reverse in (False, True)
        for size in sizes
        for block in range(blocks)
        for slot in range(slots)
        for name in names
    }
    print(letters, names, "max clock uncertainty", round(max(r["uncertainty"] for r in rows), 2))
    for n in sizes:
        for label, low, high in [
            ("ready", 0, 0),
            ("early", 1, 99),
            ("later", 100, 500),
            ("all", 0, 500),
        ]:
            arms = [
                [
                    r
                    for r in rows
                    if r["size"] == n and low <= r["delay"] <= high and r["name"] == name
                ]
                for name in names
            ]
            assert all(
                len({(r["reverse"], r["block"], r["slot"], r["delay"]) for r in group}) == 1
                for group in zip(*arms, strict=True)
            )
            for name, arm in zip(names, arms, strict=True):
                ms = sum(r["ms"] for r in arm)
                base = sum(r["ms"] for r in arms[0])
                print(
                    letters,
                    n,
                    label,
                    name,
                    len(arm),
                    round(ms, 2),
                    round(100 * (1 - ms / base), 2),
                    *[round(sum(r[key] for r in arm), 1) for key in ("task", "cpu", "reads")],
                    round(sorted(r["lag"] for r in arm)[math.ceil(len(arm) * 0.95) - 1], 2),
                    sum(len(r["windows"]) for r in arm),
                )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    for letters in ("ab", "cd", "ef", "gh", "ij"):
        names = (
            ["baseline", "dense", "short"]
            if letters in ("ab", "cd")
            else ["baseline", "balanced" if letters == "ef" else "shifted"]
        )
        summarize(root, letters, names)


if __name__ == "__main__":
    main()
