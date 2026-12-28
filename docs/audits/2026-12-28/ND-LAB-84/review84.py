"""Check both arms against the same probe and Save contract before comparing durations."""

import json
import sys
from pathlib import Path
from statistics import median

import probe84
import review83


def read(path):
    return json.loads(path.read_bytes())


def check(root, group):
    reference = None
    stamp = None
    pairs = []
    for i in range(probe84.ROUNDS[group]):
        pair = []
        timings = []
        for arm in probe84.ARMS:
            dest = root / group / f"p{i}-{arm}"
            report = read(dest / "samples.json")
            samples = report["samples"]
            rows = [s["row"] for s in samples]
            if reference is None:
                reference = rows, report["code"]
            assert (rows, report["code"]) == reference
            assert [row["size"] for row in rows] == [3, 1000]
            clocks = report["clocks"]
            clocks["external"] = read(dest / "external.json")
            clocks["other"] = clocks["preflight"] - clocks["stop"]
            for sample in samples:
                size = sample["size"]
                clocks[f"stop_{size}"] = sample["stop"]
            if group in ("valid", "all"):
                data, timing, costs = review83.inspect(dest, group, True)
                assert len(costs) == (4 if group == "valid" else 22)
                if stamp is None:
                    stamp = data
                assert stamp == data
                timings.append(timing)
            pair.append(clocks)
        if timings:
            result = review83.run.compare(*timings)["workload"]
            assert set(result["differences"]) <= {"polling"}
            for arm in ("before", "after"):
                assert set(result[arm]["issues"]) == (
                    {"assurance_gap", "nonpassing_test", "unsuccessful_run"}
                    if group == "all"
                    else set()
                )
            if group == "all":
                assert result["wall_change_pct"] is None
        pairs.append(pair)
    print(group, reference)
    for metric in pairs[0][0]:
        scale = 1 if metric == "ticks" else 1000
        a = [pair[0][metric] * scale for pair in pairs]
        b = [pair[1][metric] * scale for pair in pairs]
        delta = [y - x for x, y in zip(a, b, strict=True)]
        print(group, metric, *[round(v, 3) for v in (median(a), median(b), median(delta), *delta)])
    (root / group / "report.json").write_text(json.dumps(pairs))


if __name__ == "__main__":
    assert __debug__
    for name in sys.argv[2:]:
        check(Path(sys.argv[1]).resolve(), name)
