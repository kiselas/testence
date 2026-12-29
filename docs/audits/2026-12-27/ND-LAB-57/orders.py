"""Four paired complete runs per observer setting with identical order evidence."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from trial import HERE, selector

sys.path[:0] = [str(HERE.parent / k) for k in ("ND-LAB-54", "ND-LAB-48")]
from driver import fixture, run  # noqa: E402
from scale import check  # noqa: E402

PAIRS = 4
COUNT = 12
LABELS = ("raw", "marked")


def page(mode):
    source = (HERE.parent / "ND-LAB-48/catalog.html").read_text(encoding="utf-8")
    assert source.count("<script>") == 1 and mode in LABELS
    timer = """<script>
    window.lab57={origin:performance.timeOrigin,ticks:[],hidden:document.hidden,begin:performance.now()};
    document.addEventListener("visibilitychange",()=>window.lab57.hidden=true);
    if (ACTIVE) window.lab57.handle=setInterval(()=>window.lab57.ticks.push(performance.now()),8);"""
    return source.replace(
        "<script>", timer.replace("ACTIVE", "true " if mode == "marked" else "false")
    )


def series(root):
    root.mkdir()
    launch = HERE.parent / "ND-LAB-51/launch.cjs"
    options = os.environ.get("NODE_OPTIONS", "") + f' --require="{launch.as_posix()}"'
    times = {}
    work = None
    for mode in LABELS:
        (root / (mode + ".js")).write_text(selector(mode), encoding="utf-8")
    for i in range(PAIRS):
        for mode in LABELS[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{mode}"
            cmd = [sys.executable, "-B", str(HERE / "orders.py"), str(out), mode]
            env = dict(os.environ, NODE_OPTIONS=options, LAB57_SELECTOR=str(root / (mode + ".js")))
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
            assert work == stamp and len(list(out.glob("*.clocks"))) == 4
            times[out.name] = elapsed
            print(out.name, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        fixture.START_PROBE += "\n" + (HERE / "observe.py").read_text(encoding="utf-8")
        run(folder, "eager", channel="chromium", catalog=page(sys.argv[2]), cases=COUNT)
