"""Run the same two checked Save matrices against both source archives."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-83"))
import series83  # noqa: E402

A = "972bc25a47d9a2891aecbb320830cb87e4be9858"
B = "f8b2c3ac8f9d2960f2a4e95c2b78a8f0e37c1193"
ARMS = ("base", "check")


def series(root, group):
    dest = root / group
    dest.mkdir()
    for i in range(4):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            path = dest / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        series83.__file__,
                        str(path),
                        "child",
                        str(project),
                        group,
                        "check",
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                external = time.perf_counter() - start
            (path / "external.json").write_text(json.dumps(external))
            print(
                group,
                path.name,
                round(external, 4),
                (path / "durations.json").read_text(),
                flush=True,
            )


def check(root, group):
    import review83

    stamp = None
    samples = []
    for i in range(4):
        clocks = []
        timings = []
        for arm in ARMS:
            dest = root / group / f"p{i}-{arm}"
            data, timing, costs = review83.inspect(dest, group, True)
            assert len(costs) == (4 if group == "valid" else 22)
            if stamp is None:
                stamp = data
            assert data == stamp
            timings.append(timing)
            clock = json.loads((dest / "durations.json").read_bytes())
            clock["external"] = json.loads((dest / "external.json").read_bytes())
            clocks.append(clock)
        result = review83.run.compare(*timings)["workload"]
        assert set(result["differences"]) <= {"polling"}
        for side in ("before", "after"):
            assert set(result[side]["issues"]) == (
                {"assurance_gap", "nonpassing_test", "unsuccessful_run"}
                if group == "all"
                else set()
            )
        if group == "all":
            assert result["wall_change_pct"] is None
        samples.append(clocks)
    for metric in samples[0][0]:
        a = [pair[0][metric] * 1000 for pair in samples]
        b = [pair[1][metric] * 1000 for pair in samples]
        delta = [y - x for x, y in zip(a, b, strict=True)]
        print(group, metric, *[round(v, 3) for v in (median(a), median(b), median(delta), *delta)])
    (root / group / "report.json").write_text(json.dumps(samples))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        series83.BASE = A
        series83.archive(root, B)
    elif mode == "review":
        for name in series83.CASES:
            check(root, name)
    else:
        assert mode in series83.CASES
        series(root, mode)
