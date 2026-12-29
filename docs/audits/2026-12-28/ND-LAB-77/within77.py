"""Cross over the fingerprint path on a worker without touching the actual UI actions."""

import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median

import orders77
import scope77

SWITCH = """
import json
import os
from testence.engine import playwright_cdp

ordinal=0

@pytest.fixture(autouse=True)
def switch(number,monkeypatch):
    global ordinal
    worker=os.environ["PYTEST_XDIST_WORKER"]
    index=ordinal
    ordinal+=1
    arm=(int(worker[-1])+index+index//2+BLOCK)%2
    matches=[]
    original=playwright_cdp.is_scoped_role

    def choose(locator,target):
        valid=original(locator,target)
        if valid:
            matches.append(target.describe())
        return valid and bool(arm)

    monkeypatch.setattr(playwright_cdp,"is_scoped_role",choose)
    yield
    assert matches==["role='button' name='Save' within=(css='#checkout')"]
    with open(f"choice-{number}.json","x") as stream:
        json.dump([worker,index,arm],stream)
"""


def prepare(bench, mode):
    scope77.prepare(bench, mode)
    bench.START_PROBE += "\n" + SWITCH.replace("BLOCK", str(block))
    main = bench.main

    def measured():
        sys.argv.extend(["--offset-ms", "0"])
        main()

    bench.main = measured


def compare(folder):
    from trace77 import base, cell
    from verify77 import BUTTON

    folder.mkdir()
    ref = base.read(folder.parent / "stock-large-ab/times.json")["identities"]["candidate"]
    pairs = {"large": [], "small": []}
    for i in range(4):
        for size in list(pairs)[:: 1 if i % 2 == 0 else -1]:
            name = f"{size}-{i}"
            with (folder / f"{name}.log").open("x") as log:
                subprocess.run(
                    [sys.executable, "-B", __file__, str(folder), size, str(i)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
            stamp, clock, steps = cell(folder, name)
            assert stamp == ref and len(steps) == 32
            workers = {f"gw{j}": [] for j in range(4)}
            for rows in base.attempts(folder / name / "runs" / f"session-{name}"):
                n = base.NUMBERS[rows[0]["parameters"]["number"]]
                w, j, arm = base.read(folder / name / f"choice-{n}.json")
                assert rows[0]["worker"] == w and j == len(workers[w])
                assert arm == (int(w[-1]) + j + j // 2 + i) % 2
                ends = [e for e in rows if e["kind"] == "step.end"]
                assert ends[3]["fingerprint"] == BUTTON
                assert [ends[k]["fingerprint"]["text"] for k in (1, 4)] == ["Pending", "Saved"]
                click, saved = (e["duration_ms"] for e in ends[3:5])
                workers[w].append(
                    (
                        arm,
                        click,
                        saved,
                        click + saved,
                        sum(e["duration_ms"] for e in ends),
                        rows[-1]["duration_ms"],
                    )
                )
            (folder / name / "pairs.json").write_text(json.dumps(workers))
            for samples in workers.values():
                for j in range(0, len(samples) - 1, 2):
                    a, b = sorted(samples[j : j + 2])
                    assert a[0] == 0 and b[0] == 1
                    pairs[size].append((a, b))
            print(name, [len(v) for v in workers.values()], clock["through_ci_ms"], flush=True)
    for size, rows in pairs.items():
        for j, key in enumerate(("click", "saved", "both", "steps", "attempt"), 1):
            delta = [b[j] - a[j] for a, b in rows]
            print(
                size,
                key,
                len(rows),
                sum(v < 0 for v in delta),
                round(median(delta), 3),
                [round(median(r[k][j] for r in rows), 3) for k in (0, 1)],
            )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        compare(folder)
    else:
        size, block = sys.argv[2:]
        name = f"{size}-{block}"
        scope77.arm = "panel"
        scope77.folder = orders77.folder = folder
        scope77.name = orders77.name = name
        orders77.arm = size
        orders77.run.cycle.trial.prepare = prepare
        orders77.run.cycle.trial.cell(folder, folder.parent / "candidate", name, 32, "stock")
