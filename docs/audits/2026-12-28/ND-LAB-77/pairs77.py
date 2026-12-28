"""Paired page and panel scopes with the same search term, markup and assertions."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scope77 import ARMS
from series77 import HERE, base, cell


def run(folder, mode, size, pairs, same_panel=False):
    arms = ("base", "candidate") if same_panel else ARMS
    folder.mkdir()
    results = {}
    refs = {}
    for i in range(pairs):
        for arm in arms[:: 1 if i % 2 == 0 else -1]:
            name = f"p{i}-{arm}"
            with (folder / f"{name}.log").open("x") as log:
                start = time.perf_counter_ns()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(HERE / "scope77.py"),
                        str(folder),
                        name,
                        "panel" if same_panel else arm,
                        mode,
                        size,
                        *(["candidate"] if arm == "candidate" else []),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                elapsed = (time.perf_counter_ns() - start) / 1e6
            stamp, clock, steps = cell(folder, name)
            assert stamp == refs.setdefault(arm, stamp) and len(steps) == 32
            assert base.read(folder / name / "ci.json")["quality"]["mode"] == "assurance"
            results[name] = dict(
                process=elapsed, pytest=clock["pytest_ms"], through=clock["through_ci_ms"]
            )
            print(name, round(elapsed, 2), clock["through_ci_ms"], flush=True)
            (folder / "times.json").write_text(json.dumps(dict(results=results, identities=refs)))
        assert (folder / f"p{i}-{arms[0]}.form.json").read_bytes() == (
            folder / f"p{i}-{arms[1]}.form.json"
        ).read_bytes()


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    mode, size = sys.argv[2:4]
    assert mode in ("stock", "probe") and size in ("small", "large")
    run(Path(sys.argv[1]).resolve(), mode, size, int(sys.argv[4]), sys.argv[5:] == ["panel"])
