"""Only vary how the local server writes the GET /form response."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from delivery import HERE, MODES, PAIRS, monitor, save

LAB = HERE.parent / "ND-LAB-57"
sys.path.insert(0, str(LAB))
from orders import COUNT, check, fixture, page, run, selector  # noqa: E402


def series(root):
    root.mkdir()
    launch = HERE.parent / "ND-LAB-51/launch.cjs"
    observer = HERE / "worker.cjs"
    options = (
        os.environ.get("NODE_OPTIONS", "")
        + f' --require="{launch.as_posix()}" --require="{observer.as_posix()}"'
    )
    js = root / "marked.js"
    js.write_text(selector("marked"), encoding="utf-8")
    work = None
    times = {}
    for i in range(PAIRS):
        for mode in MODES[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{mode}-marked"
            cmd = [sys.executable, "-B", __file__, str(out), mode]
            env = dict(os.environ, NODE_OPTIONS=options, LAB57_SELECTOR=str(js))
            with out.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    cmd, check=True, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=240
                )
                elapsed = time.perf_counter() - start
            data = check(out, COUNT, "full", traced=True)
            stamp = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")]
            if work is None:
                work = stamp
            assert (
                work == stamp
                and len(list(out.glob("*.clocks"))) == len(list(out.glob("*.net"))) == 4
            )
            times[out.name] = elapsed
            print(out.name, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(times))


def cell(folder, mode):
    assert mode in MODES
    records = []
    fixture.TargetApp = monitor(fixture.TargetApp, mode, records)
    fixture.START_PROBE += "\n" + (LAB / "observe.py").read_text(encoding="utf-8")
    run(folder, "eager", channel="chromium", catalog=page("marked"), cases=COUNT)
    save(folder / "server.json", records)
    assert len(records) == COUNT and all(r["path"] == "/form" for r in records)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        cell(folder, sys.argv[2])
