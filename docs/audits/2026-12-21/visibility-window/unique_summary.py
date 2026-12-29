"""Check completeness and compare paired unique and ordinary bound reads."""

import argparse
import json
import math
from pathlib import Path


def summarize(paths):
    data = {}
    for direction, path in enumerate(paths):
        for line in path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            assert item["reverse"] is bool(direction)
            key = direction, item["n"], item["name"], item["i"], item["arm"]
            assert key not in data
            assert all(math.isfinite(item[k]) and item[k] > 0 for k in ("first", "total", "task"))
            assert item["first"] < item["total"]
            data[key] = item
    for name in ("within", "heading"):
        for n in (1, 50, 1000):
            pairs = []
            for direction in (0, 1):
                for i in range(18):
                    target = (0, n // 2, n - 1)[(i // 2) % 3]
                    a, b = [data.pop((direction, n, name, i, k)) for k in ("ordinary", "unique")]
                    assert a["index"] == b["index"] == target
                    pairs.append((a, b))
            print(name, n)
            for k in ("first", "total", "task"):
                baseline = sum(a[k] for a, b in pairs)
                changed = sum(b[k] for a, b in pairs)
                wins = sum(a[k] > b[k] for a, b in pairs)
                print(
                    k,
                    f"{baseline:.2f} {changed:.2f} {1 - changed / baseline:.2%} {wins}/{len(pairs)}",
                )
            print(
                "total saved by direction",
                *[
                    f"{1 - sum(b['total'] for a, b in pairs[i : i + 18]) / sum(a['total'] for a, b in pairs[i : i + 18]):.2%}"
                    for i in (0, 18)
                ],
            )
    assert not data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", type=Path, nargs=2)
    summarize(parser.parse_args().paths)
