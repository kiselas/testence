"""Count the whole process including the first-worker offsets."""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-44"))
from analyze import compare, dist, inspect, read, record  # noqa: E402


def measure(root):
    times = json.loads((root / "times.json").read_text(encoding="utf-8-sig"))
    assert set(times) == {"0", "175"} and all(len(v) == 6 for v in times.values())
    identity = None
    samples = {}
    for mode in ("0", "175"):
        samples[mode] = series = []
        for i, elapsed in enumerate(times[mode]):
            path = root / f"p{i}-{mode}"
            data = read(path / "result.json")
            assert data["verified"] == data["variants"] == 12
            assert data["pytest"] == data["ci"] == 0
            assert data["run_id"] == f"session-p{i}-{mode}"
            for j in range(4):
                assert int((path / f"start-gw{j}.txt").read_text()) == j * int(mode)
            stats, report, target = inspect(path, mode, mixed=False)
            (media,) = [
                item for item in data["timing"]["lifecycle"] if item["name"] == "page.emulation"
            ]
            assert media["n"] == 12
            if identity is None:
                identity = target
            assert identity == target
            rows = record(path, "plain")
            first = [r for r in rows if r["role"] == "first"]
            assert len(first) == 4
            assert elapsed * 1e3 >= data["clock"]["through_ci_ms"]
            series.append(
                dict(
                    report=report,
                    emulation=media["ms"],
                    first=first,
                    rest=[r for r in rows if r["role"] == "rest"],
                    elapsed=elapsed,
                    through=data["clock"]["through_ci_ms"],
                    wall=report["wall_ms"],
                    launch=stats["browser.launch"],
                    setup=stats["setup.first"],
                    attempt=stats["attempt.first"],
                )
            )
        for k in ("elapsed", "through", "wall"):
            print(mode, k, dist([r[k] for r in series]))
        for k in ("launch", "setup", "attempt"):
            print(mode, k, dist([v for r in series for v in r[k]]))
        for k in ("first", "rest"):
            vals = [v["engine"] for r in series for v in r[k]]
            print(mode, k, len(vals), dist(vals), ">=300", sum(x >= 300 for x in vals))
        for j in range(4):
            print(
                mode,
                j,
                [v["engine"] for r in series for v in r["first"] if v["worker"] == f"gw{j}"],
            )
    changes = []
    for a, b in zip(samples["0"], samples["175"], strict=True):
        paired = compare(a["report"], b["report"])["workload"]
        assert paired["wall_change_pct"] is not None, paired
        changes.append(b["elapsed"] - a["elapsed"])
    print("seconds", changes, "median", statistics.median(changes), "total", sum(changes))
    (root / "summary.json").write_text(json.dumps(samples, indent=2))

    return samples, identity


def aggregate(root):
    first, a = measure(root)
    repeat, b = measure(root / "repeat")
    assert a == b
    for key in ("elapsed", "through", "wall", "emulation"):
        baseline = [r[key] for s in (first, repeat) for r in s["0"]]
        delayed = [r[key] for s in (first, repeat) for r in s["175"]]
        changes = [v - u for u, v in zip(baseline, delayed, strict=True)]
        print(
            key,
            "median",
            statistics.median(baseline),
            statistics.median(delayed),
            "wins",
            sum(d < 0 for d in changes),
            "median diff",
            statistics.median(changes),
            "totals",
            sum(baseline),
            sum(delayed),
            "pct",
            100 * (sum(delayed) / sum(baseline) - 1),
        )
    for mode in ("0", "175"):
        for key in ("first", "rest"):
            clicks = [v["engine"] for s in (first, repeat) for r in s[mode] for v in r[key]]
            print("combined", mode, key, len(clicks), dist(clicks), sum(x >= 300 for x in clicks))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    aggregate(Path(sys.argv[1]))
