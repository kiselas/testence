"""Isolate an experiment on context defaults from the production engine."""

import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

BASE = "d1aa6a6"
FILE = Path("src/testence/engine/playwright_cdp.py")


def prepare(root):
    blob = subprocess.check_output(
        ["git", "archive", "--format=zip", BASE, "src", "bench/session_scale.py"]
    )
    for mode in ("page", "context"):
        path = root / mode
        path.mkdir()
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            archive.extractall(path)
    engine = root / "context" / FILE
    source = engine.read_text(encoding="utf-8")
    for before, after in (
        (
            "        if not self.emulation:",
            """        if self.reduce_motion and not self.cdp_url and not self.user_data_dir:
            options["reduced_motion"] = "reduce"
        if not self.emulation:""",
        ),
        (
            "                if self.reduce_motion:\n                    self._page.emulate_media",
            "                if self.reduce_motion and (self.cdp_url or self.user_data_dir):\n                    self._page.emulate_media",
        ),
    ):
        assert source.count(before) == 1
        source = source.replace(before, after)
    engine.write_bytes(source.encode())


def measure(root):
    times = {"page": [], "context": []}
    ref = None
    for i in range(6):
        for mode in list(times)[:: (-1 if i % 2 else 1)]:
            path = root / f"p{i}-{mode}"
            source = root / mode
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(source / "bench/session_scale.py"),
                        "--out",
                        str(path),
                        "--cases",
                        "12",
                    ],
                    env=dict(os.environ, PYTHONPATH=str(source / "src")),
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                seconds = time.perf_counter() - start
            data = json.loads((path / "result.json").read_bytes())
            assert data["verified"] == data["variants"] == 12
            assert data["pytest"] == data["ci"] == 0 and len(data["timing"]["workers"]) == 4
            identity = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")]
            if ref is None:
                ref = identity
            assert ref == identity
            times[mode].append(seconds)
            print(i, mode, round(seconds, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    root = Path(sys.argv[1]).resolve()
    {"prepare": prepare, "measure": measure}[sys.argv[2]](root)
