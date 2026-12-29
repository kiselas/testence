"""Paired full Chromium runs. The diagnostic arm records timings, never issues input."""

import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "2026-12-27"
REV = "85c9c5635065edaf96e49d35c2c690d076c6344d"


def fixture(out, mode):
    sys.path.insert(0, str(out.parent / "source/bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parent.parent == out.parent / "source/src"
    script = (HERE / "frames81.js").read_text(encoding="utf-8")

    class Observe(bench.Handler):
        def send(self, body, status=200, content_type="application/json"):
            if content_type == "text/html":
                assert self.path.startswith("/form/") and body.count("<button>Save</button>") == 1
                body += "<script>" + script + "</script>"
            super().send(body, status, content_type)

    if mode == "new":
        os.environ.update(
            PYTEST_PLUGINS="nd_probe81",
            LAB44_DIR=str(out),
            LAB44_METER=(HERE.parent / "ND-LAB-77/clock.cjs").as_posix(),
            ORIGINAL_METER=str(LAB / "ND-LAB-44/meter.cjs"),
        )
    else:
        assert mode == "base"
    result = bench.run(
        out,
        list(bench.OUTCOMES),
        channel="chromium",
        handler=Observe if mode == "new" else bench.Handler,
    )
    assert result["results"] == bench.OUTCOMES and result["quality"] == 10


def capture(root, pilot):
    sys.path.insert(0, str(LAB / "ND-LAB-52"))
    from matrix import check

    root.mkdir()
    source = root / "source"
    raw = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=zip",
            REV,
            "src",
            "bench/session_scale.py",
            "bench/persistence_proof.py",
        ]
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(source)
    shutil.copyfile(LAB / "ND-LAB-44/probe.py", source / "src/nd_probe81.py")
    preload = (LAB / "ND-LAB-52/launch.cjs").as_posix()
    times = {"base": [], "new": []}
    for i in range(1 if pilot else 6):
        for mode in ["new"] if pilot else list(times)[:: 1 if i % 2 == 0 else -1]:
            out = root / f"p{i}-{mode}"
            env = dict(
                os.environ,
                LAB52_DIR=str(out),
                PYTHONPATH=str(source / "src"),
                NODE_OPTIONS=os.environ.get("NODE_OPTIONS", "") + f' --require="{preload}"',
            )
            with out.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(out), mode],
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                )
                elapsed = time.perf_counter() - start
            data = check(out, "full")
            times[mode].append(elapsed)
            print(out.name, round(elapsed, 4), sum(data["reads"].values()), flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH") and not os.environ.get("PYTEST_PLUGINS")
    folder, action = Path(sys.argv[1]).resolve(), sys.argv[2]
    if action in ("pilot", "capture"):
        capture(folder, action == "pilot")
    else:
        fixture(folder, action)
