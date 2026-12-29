"""One fresh four-worker pytest process per cell. Keep all failed attempts."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[3] / "bench"
sys.path.insert(0, str(BENCH))
from persistence_proof import OUTCOMES  # noqa: E402

CHANNELS = {"full": "chromium", "shell": "chromium-headless-shell"}
BINARY = {"full": "chrome.exe", "shell": "chrome-headless-shell.exe"}


def read(path):
    return json.loads(path.read_bytes())


def check(path, name):
    data = read(path / "result.json")
    assert data["id"] == "fresh-" + path.name and data["channel"] == CHANNELS[name]
    assert data["attempts"] == len(OUTCOMES) == 22 and data["results"] == OUTCOMES
    assert (data["pytest"], data["quality"]) == (1, 10)
    assert data["reads"]["client-repair"] == data["writes"]["client-repair"] == 2
    assert sum(data["writes"].values()) == 24
    assert len(list(path.glob("*.browser"))) == 4
    for worker in range(4):
        assert (path / f"gw{worker}.browser").read_text() == BINARY[name]
    return data


def paired(root):
    root.mkdir()
    times = {key: [] for key in CHANNELS}
    preload = (HERE / "launch.cjs").as_posix()
    options = os.environ.get("NODE_OPTIONS", "") + f' --require="{preload}"'
    for i in range(6):
        for name in list(CHANNELS)[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{name}"
            cmd = [
                sys.executable,
                "-B",
                str(BENCH / "persistence_proof.py"),
                "--channel",
                CHANNELS[name],
                "--out",
                str(out),
                "--group",
                "all",
            ]
            env = dict(os.environ, NODE_OPTIONS=options, LAB52_DIR=str(out))
            with out.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    cmd, check=True, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=300
                )
                elapsed = time.perf_counter() - start
            data = check(out, name)
            times[name].append(elapsed)
            print(out.name, round(elapsed, 4), sum(data["reads"].values()), flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    paired(Path(sys.argv[1]).resolve())
