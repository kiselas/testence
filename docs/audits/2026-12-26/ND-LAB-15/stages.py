"""Partition ND-LAB-14 wall time without re-running or filtering any browser samples."""

import argparse
import json
from pathlib import Path
from statistics import mean, median


def split(arm):
    """A completed native text wait includes any preceding probe timeouts."""
    groups = []
    elapsed = 0.0
    for _, status, ms in arm["windows"]:
        assert status in {"timeout", "ok"} and ms >= 0
        elapsed += ms
        if status == "ok":
            groups.append(elapsed)
            elapsed = 0.0
    assert arm["windows"][-1][1] == "ok"
    if "task" in arm:
        before, pending, ready, after = groups
        return dict(
            before=before,
            pending=pending,
            ready=ready,
            after=after,
            remainder=arm["ms"] - sum(groups),
            total=arm["ms"],
            task=arm["task"],
        )
    (wait,) = groups
    repeats = 3 * arm["warm"]
    return dict(
        goto=arm["cycle"] - arm["result"],
        wait=wait,
        capture=arm["first"],
        remainder=arm["result"] - wait - arm["first"],
        cycle=arm["cycle"],
        repeats=repeats,
        reference=arm["follow"] - arm["cycle"] - repeats,
        total=arm["follow"],
    )


def show(label, samples):
    print(label, len(samples))
    print("stage             avg0     avg1    delta   delta50   wins1")
    for key in samples[0][2]:
        pairs = [(a[key], b[key]) for _, _, a, b in samples]
        delta = [y - x for x, y in pairs]
        a, b = zip(*pairs, strict=True)
        print(
            f"{key:14} {mean(a):7.2f} {mean(b):8.2f} {mean(delta):8.2f}"
            f" {median(delta):9.2f} {sum(d < 0 for d in delta):7}"
        )
    metric = "cycle" if label.startswith("goto") else "total"
    for direction in "AB":
        for arm in (0, 1):
            values = [
                b[metric] - a[metric]
                for series, first, a, b in samples
                if series == direction and first == arm
            ]
            print(direction, arm, metric, len(values), f"{mean(values):+.2f}")


def pilot(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for size, n in ((50, 18), (1000, 6)):
        group = [r for r in rows if r["size"] == size]
        assert len(group) == n
        assert all(len(r["arms"]) == 3 and sorted(r["order"]) == [0, 1, 2] for r in group)
        for arm in (0, 1, 2):
            results = [split(r["arms"][arm]) for r in group]
            values = [r["ready"] for r in results]
            print(size, arm, n, "ready >= 395 ms", sum(t >= 395 for t in values))
            for key in ("ready", "total", "task"):
                durations = [r[key] for r in results]
                print(key, f"mean {mean(durations):.2f} median {median(durations):.2f}")


def main(root):
    if root.is_file():
        pilot(root)
        return
    for size in (1, 100, 1000):
        samples = []
        for reverse, series in enumerate("AB"):
            path = root / f"pair{series}" / f"{size}.json"
            rows = json.loads(path.read_text(encoding="utf-8"))
            for shape in ("list", "record", "report"):
                for i, (left, right) in enumerate(rows[shape]):
                    samples.append((series, (i + reverse) % 2, split(left), split(right)))
        show(f"goto/{size}", samples)

    for size in (50, 1000):
        samples = []
        slow = [[], []]
        for series in "AB":
            path = root / f"refresh{series}.jsonl"
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row["size"] != size:
                    continue
                left, right = row["arms"]
                samples.append((series, row["first"], split(left), split(right)))
                if size == 50:
                    for side, arm in enumerate((left, right)):
                        ready = samples[-1][2 + side]["ready"]
                        if ready >= 395:
                            last = [ms for _, status, ms in arm["windows"] if status == "ok"][2]
                            slow[side].append((round(ready - last, 2), round(last, 2)))
        show(f"refresh/{size}", samples)
        for arm in (0, 1):
            if slow[arm]:
                print(arm, "ready (prior probes, final probe)", slow[arm])
            ready = [sample[2 + arm]["ready"] for sample in samples]
            print(arm, "ready >= 395 ms", sum(t >= 395 for t in ready), "/", len(ready))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    main(parser.parse_args().root)
