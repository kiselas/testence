"""Identical plans, operations, catalog positions, worker count and proof checks per pair."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from variant import MODES

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("ND-LAB-54", "ND-LAB-48")]
from driver import fixture  # noqa: E402
from scale import LAB52, check, run  # noqa: E402

PAIRS = 8
SIZES = (3, 1000)
N = 12


def catalog(size):
    assert size in SIZES
    page = (HERE.parent / "ND-LAB-48/catalog.html").read_text(encoding="utf-8")
    loop = "for (let i=0;i<100;i++)"
    assert page.count(loop) == 1
    # Leave all three reviewed controls in the same positions and on screen.
    return page.replace(
        loop, f"for (const i of [12,54,93,...Array.from({{length:{size - 3}}},(_,k)=>k+100)])"
    )


def run_arm(out, size):
    fixture.START_PROBE += "\n" + (HERE / "probe.py").read_text(encoding="utf-8")
    page = catalog(size)
    run(out, "plain-eager", channel="chromium", cases=N, catalog=page)
    (out / "catalog.sha256").write_text(hashlib.sha256(page.encode()).hexdigest())


def order(i, size):
    return MODES[:: (-1 if (i // 2 + (size == 3)) % 2 else 1)]


def series(root):
    root.mkdir()
    options = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{(LAB52 / "launch.cjs").as_posix()}"'
    )
    times = {}
    seen = None
    for i in range(PAIRS):
        for size in SIZES[:: (-1 if i % 2 else 1)]:
            for mode in order(i, size):
                out = root / f"p{i}-{size}-{mode}"
                cmd = [sys.executable, "-B", str(HERE / "cycle.py"), str(out), str(size)]
                env = dict(
                    os.environ,
                    NODE_OPTIONS=options,
                    LAB52_DIR=str(out),
                    LAB56_MODE=mode,
                    LAB56_DIR=str(HERE),
                )
                with out.with_suffix(".log").open("x") as log:
                    start = time.perf_counter()
                    subprocess.run(
                        cmd, check=True, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=240
                    )
                    elapsed = time.perf_counter() - start
                data = check(out, N, "full")
                stamp = [
                    data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")
                ]
                if seen is None:
                    seen = stamp
                assert stamp == seen
                assert len(list(out.glob("*.reads"))) == 4
                total = 0
                for w in range(4):
                    info = json.loads((out / f"gw{w}.reads").read_bytes())
                    assert (
                        info["mode"] == mode and len(info["receipts"]) == len(info["durations"]) > 0
                    )
                    total += len(info["receipts"])
                assert total == N * 3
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
        run_arm(folder, int(sys.argv[2]))
