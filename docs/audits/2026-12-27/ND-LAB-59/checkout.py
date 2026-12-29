"""Same 12 orders and four Chromium workers with and without renderer capture."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "ND-LAB-57"
sys.path.insert(0, str(LAB))
from orders import COUNT, PAIRS, check, fixture, page, run, selector  # noqa: E402

MODES = ("control", "trace")


def catalog():
    source = page("marked")
    anchor = "window.lab57.handle=setInterval(()=>window.lab57.ticks.push(performance.now()),8);"
    assert source.count(anchor) == 1
    return source.replace(
        anchor,
        anchor
        + """
    window.lab57.startMark=performance.mark("lab58-0-a").startTime;
    Object.defineProperty(window.lab57,"end",{configurable:true,set(value){
        this.endMark=performance.mark("lab58-0-b").startTime;
        Object.defineProperty(this,"end",{value,enumerable:true});
    }});""",
    )


def series(root):
    root.mkdir()
    launch = HERE.parent / "ND-LAB-51/launch.cjs"
    options = os.environ.get("NODE_OPTIONS", "") + f' --require="{launch.as_posix()}"'
    js = root / "marked.js"
    js.write_text(selector("marked"), encoding="utf-8")
    times = {}
    work = None
    for i in range(PAIRS):
        for mode in MODES[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{mode}-marked"
            cmd = [sys.executable, "-B", __file__, str(out), mode]
            env = dict(
                os.environ,
                NODE_OPTIONS=options,
                LAB57_SELECTOR=str(js),
                LAB59_MODE=mode,
                LAB59_TOOLS=str(HERE.parent / "ND-LAB-58"),
            )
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
            assert len(list(out.glob("*.spans.json"))) == (COUNT if mode == "trace" else 0)
            times[out.name] = elapsed
            print(out.name, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(times))


def cell(folder, mode):
    assert mode in MODES and mode == os.environ["LAB59_MODE"]
    clocks = (LAB / "observe.py").read_text(encoding="utf-8")
    anchor = "def browser_clocks(ex, request):"
    assert clocks.count(anchor) == 1
    fixture.START_PROBE += "\n" + (HERE / "action_trace.py").read_text(encoding="utf-8")
    fixture.START_PROBE += "\n" + clocks.replace(
        anchor, "def browser_clocks(ex, request, renderer_trace):"
    )
    run(folder, "eager", channel="chromium", catalog=catalog(), cases=COUNT)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        cell(folder, sys.argv[2])
