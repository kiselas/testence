"""Check the exact browser workload before comparing the process and shutdown spans."""

import json
import statistics
import sys
from pathlib import Path

from cycle import BASE, NEW

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-44"))
from analyze import compare, inspect, read, record  # noqa: E402


def measure(root):
    times = read(root / "times.json")
    assert tuple(times) == (BASE, NEW) and all(len(v) == 10 for v in times.values())
    samples = {BASE: [], NEW: []}
    target = None
    for i in range(10):
        pair = []
        for version in (BASE, NEW):
            path = root / f"p{i}-{version}"
            result = read(path / "result.json")
            stop = read(path / "stop.json")
            assert result["run_id"] == "session-" + path.name
            assert (
                result["verified"] == result["variants"] == 12
                and result["pytest"] == result["ci"] == 0
            )
            assert stop["requests"] == sum(result["counts"].values()) == 84
            assert stop["shutdown"] >= 0 and stop["last_to_stop"] >= 0
            _, report, identity = inspect(path, version, mixed=False)
            if target is None:
                target = identity
            assert target == identity
            assert len(record(path, "plain")) == 12
            pair.append(report)
            elapsed = times[version][i] * 1000
            through = result["clock"]["through_ci_ms"]
            assert elapsed >= through + stop["shutdown"]
            samples[version].append(
                dict(elapsed=elapsed, through=through, outside=elapsed - stop["shutdown"], **stop)
            )
        assert compare(*pair)["workload"]["wall_change_pct"] is not None
    (root / "summary.json").write_text(json.dumps(samples, indent=2))
    for key in ("elapsed", "shutdown", "outside", "through", "last_to_stop", "connections"):
        a, b = ([r[key] for r in values] for values in samples.values())
        changes = [v - u for u, v in zip(a, b, strict=True)]
        print(
            key,
            "median",
            round(statistics.median(a), 3),
            round(statistics.median(b), 3),
            "sum",
            round(sum(a), 3),
            round(sum(b), 3),
            "paired",
            round(statistics.median(changes), 3),
            "wins",
            sum(d < 0 for d in changes),
            "sum pct",
            round(100 * (sum(b) / sum(a) - 1), 3),
        )
        if key == "shutdown":
            print("observations", *[list(map(lambda x: round(x, 2), series)) for series in (a, b)])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]))
