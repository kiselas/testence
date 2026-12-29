"""Keep UI, client, assertion and attempt projections fixed across both builds."""

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from worker import probe

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-43"))
from compare_runs import inspect  # noqa: E402
from review import compare  # noqa: E402

VERSIONS = ("eea949a", "2f9939f")


def measure(root):
    times = json.loads((root / "times.json").read_bytes())
    assert set(times) == set(VERSIONS)
    phases = {v: Counter() for v in VERSIONS}
    baseline = None
    mutations = 0
    reads = []
    for i in range(6):
        for version in VERSIONS:
            folder = root / f"p{i}-{version}"
            result = json.loads((folder / "result.json").read_bytes())
            assert result["pytest"] == 1 and result["quality"] == 10
            stats, _, identity = inspect(folder, version, mixed=True)
            assert len(stats["attempt.all"]) == 22
            assert len(stats["page.first"]) == 4 and len(stats["page.rest"]) == 18
            for key, values in stats.items():
                phases[version][key] += sum(values)
            print(
                "process",
                folder.name,
                round(times[version][i] * 1000),
                stats["controller"],
                "page time",
                round(sum(stats["page.first"]) + sum(stats["page.rest"])),
            )
            if baseline is None:
                baseline = identity
            assert baseline == identity
            (work, writes), outcomes = identity
            assert sum(writes.values()) == 24 and len(work) == 22
            assert Counter(outcomes.values()) == {
                "verified": 4,
                "unverified": 16,
                "violated": 1,
                "inconclusive": 1,
            }
            assert outcomes["lost"] == "violated" and outcomes["offline"] == "inconclusive"
            n, wrong = probe(folder)
            assert wrong == 0
            mutations += n
            reads.append(sum(result["reads"].values()))
    for key in phases[VERSIONS[0]]:
        left, right = [phases[v][key] for v in VERSIONS]
        print(key, round(left, 1), round(right, 1), "delta", round(right - left, 1))
    a, b = [times[v] for v in VERSIONS]
    assert len(a) == len(b) == 6 and mutations > 0
    print("mutations", mutations, "reads", min(reads), max(reads))
    print("seconds", statistics.median(a), statistics.median(b), "totals", sum(a), sum(b))
    print(
        "pct", 100 * (statistics.median(b) / statistics.median(a) - 1), 100 * (sum(b) / sum(a) - 1)
    )
    print(
        "wins",
        sum(x > y for x, y in zip(a, b, strict=True)),
        "median delta",
        statistics.median(y - x for x, y in zip(a, b, strict=True)),
    )

    return baseline, a, b


def aggregate(root):
    first, a, b = measure(root / "pairs")
    second, c, d = measure(root / "second")
    assert first == second
    left, right = a + c, b + d
    diffs = [v - u for u, v in zip(left, right, strict=True)]
    print(
        "combined",
        statistics.median(left),
        statistics.median(right),
        "pct",
        100 * (statistics.median(right) / statistics.median(left) - 1),
        "totals",
        sum(left),
        sum(right),
        100 * (sum(right) / sum(left) - 1),
        "paired",
        statistics.median(diffs),
        "wins",
        sum(x < 0 for x in diffs),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) > 2:
        compare(root, list(VERSIONS), Path(sys.argv[2]).resolve())
    elif (root / "second").is_dir():
        aggregate(root)
    else:
        measure(root)
