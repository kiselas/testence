"""Paired short and long catalog runs, alternating the order of browser launches."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB52 = HERE.parent / "ND-LAB-52"
sys.path.insert(0, str(HERE.parent / "ND-LAB-48"))
from driver import run  # noqa: E402

CHANNELS = {"full": "chromium", "shell": "chromium-headless-shell"}
BINARY = {"full": "chrome.exe", "shell": "chrome-headless-shell.exe"}
SIZES = (12, 96)
PAIRS = 6


def check(path, n, channel, *, traced=False):
    data = json.loads((path / "result.json").read_bytes())
    assert data["channel"] == CHANNELS[channel]
    assert data["run_id"] == "session-" + path.name
    assert data["pytest"] == data["ci"] == 0 and data["verified"] == data["variants"] == n
    workers = data["timing"]["workers"]
    assert len(workers) == 4 and sum(w["attempts"] for w in workers) == n
    assert all(
        w["attempts"] == w["completed"] == w["measured"] and w["repeated_attempts"] == 0
        for w in workers
    )
    close = data["timing"]["browser_close"]
    assert close["n"] == close["worker_exit_n"] == 4 and not close["failed"]
    assert not close["deadline_exceeded"] and not close["missing_duration"]
    assert len(list(path.glob("*.browser"))) == 4
    for i in range(4):
        stamp = f"node-gw{i}.json.browser" if traced else f"gw{i}.browser"
        assert (path / stamp).read_text() == BINARY[channel]
    return data


def series(root):
    root.mkdir()
    options = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{(LAB52 / "launch.cjs").as_posix()}"'
    )
    times = {}
    signature = {}
    for i in range(PAIRS):
        for n in SIZES[:: (-1 if i % 2 else 1)]:
            for channel in list(CHANNELS)[:: (-1 if (i % 2) != (n == 96) else 1)]:
                path = root / f"p{i}-{n}-{channel}"
                cmd = [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    str(path),
                    str(n),
                    channel,
                ]
                env = dict(os.environ, NODE_OPTIONS=options, LAB52_DIR=str(path))
                with path.with_suffix(".log").open("x") as log:
                    start = time.perf_counter()
                    subprocess.run(
                        cmd, check=True, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300
                    )
                    elapsed = time.perf_counter() - start
                data = check(path, n, channel)
                stamp = [
                    data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")
                ]
                assert signature.setdefault(n, stamp) == stamp
                times[path.name] = elapsed
                print(path.name, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
                (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        size = int(sys.argv[2])
        assert size in SIZES
        run(folder, "plain-eager", channel=CHANNELS[sys.argv[3]], cases=size)
