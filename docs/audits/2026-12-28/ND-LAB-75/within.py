"""Cross over the polling schedule within each worker, keeping tests and IDs intact."""

import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median

import run

MIX = """
import os
import json

ordinal = 0

@pytest.fixture(autouse=True)
def switch(ex, number, monkeypatch):
    global ordinal
    worker = os.environ["PYTEST_XDIST_WORKER"]
    index = ordinal
    ordinal += 1
    arm = (int(worker[-1]) + index + index//2 + BLOCK) % 2
    calls = []
    original = ex.engine._wait_for_visibility

    def choose(*args, **kwargs):
        if kwargs.get("first_text"):
            kwargs["first_text"] = bool(arm)
        calls.append(kwargs.get("first_text"))
        return original(*args, **kwargs)

    monkeypatch.setattr(ex.engine, "_wait_for_visibility", choose)
    yield
    assert calls == [bool(arm), False]
    with open(f"choice-{number}.json", "x") as stream:
        json.dump([worker, index, arm], stream)
"""


def prepare(bench, mode):
    run.prepare(bench, mode)
    bench.START_PROBE += "\n" + MIX.replace("BLOCK", str(block))
    main = bench.main

    def measured():
        sys.argv.extend(["--offset-ms", "0"])
        main()

    bench.main = measured


def compare(root):
    import results71 as checks

    ref = checks.base.read(root.parent / "final/stock/times.json")["identity"]
    root.mkdir()
    stats = {"stock": [], "large": []}
    for i in range(4):
        for mode in list(stats)[:: 1 if i % 2 == 0 else -1]:
            name = f"{mode}-{i}"
            with (root / (name + ".log")).open("x") as log:
                subprocess.run(
                    [sys.executable, "-B", __file__, str(root), mode, str(i)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
            stamp, clock, _ = checks.cell(root, name)
            assert stamp == ref
            per_worker = {f"gw{j}": [] for j in range(4)}
            for events in checks.base.attempts(root / name / "runs" / f"session-{name}"):
                number = checks.base.NUMBERS[events[0]["parameters"]["number"]]
                worker, index, arm = checks.base.read(root / name / f"choice-{number}.json")
                assert worker == events[0]["worker"] and index == len(per_worker[worker])
                assert arm == (int(worker[-1]) + index + index // 2 + i) % 2
                ends = [e for e in events if e["kind"] == "step.end"]
                assert [ends[j]["fingerprint"]["text"] for j in (1, 4)] == ["Pending", "Saved"]
                per_worker[worker].append(
                    (arm, number, ends[1]["duration_ms"], events[-1]["duration_ms"])
                )
            with (root / name / "pairs.json").open("x") as file:
                json.dump(per_worker, file)
            count = 0
            for rows in per_worker.values():
                for j in range(0, len(rows) - 1, 2):
                    a, b = sorted(rows[j : j + 2])
                    assert a[0] == 0 and b[0] == 1
                    stats[mode].append((a[2], b[2], b[2] - a[2], b[3] - a[3]))
                    count += 1
            print(name, count, clock["pytest_ms"], flush=True)
    for mode, rows in stats.items():
        print(
            mode,
            len(rows),
            sum(r[2] < 0 for r in rows),
            [round(median(v), 3) for v in zip(*rows, strict=True)],
        )
        for k in (0, 1):
            print(k, checks.stats([row[k] for row in rows]))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        compare(folder)
    else:
        mode = sys.argv[2]
        block = int(sys.argv[3])
        run.cycle.trial.prepare = prepare
        run.cycle.trial.cell(folder, folder.parent / "final/candidate", f"{mode}-{block}", 32, mode)
