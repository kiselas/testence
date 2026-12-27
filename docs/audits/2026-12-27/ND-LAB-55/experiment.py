"""One fixed workload per direction, balanced build and direction order."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-54"))
from scale import CHANNELS, check, run  # noqa: E402

N = 96
SEQUENCES = {"ascending": (12, 54, 93), "descending": (93, 54, 12)}
# Each combination appears in each slot once. Keep the two channels adjacent.
SCHEDULE = (
    ("ascending", "full", "shell"),
    ("descending", "shell", "full"),
    ("ascending", "shell", "full"),
    ("descending", "full", "shell"),
)


def series(root, traced):
    root.mkdir()
    observer = HERE.parent / ("ND-LAB-51" if traced else "ND-LAB-52") / "launch.cjs"
    options = os.environ.get("NODE_OPTIONS", "") + f' --require="{observer.as_posix()}"'
    times = {}
    stamps = {}
    for i, (first, a, b) in enumerate(SCHEDULE):
        (other,) = set(SEQUENCES) - {first}
        for order, channels in ((first, (a, b)), (other, (b, a))):
            for channel in channels:
                out = root / f"p{i}-{order}-{channel}"
                cmd = [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    str(out),
                    root.name,
                    order,
                    channel,
                ]
                env = dict(os.environ, NODE_OPTIONS=options, LAB52_DIR=str(out))
                with out.with_suffix(".log").open("x") as log:
                    start = time.perf_counter()
                    subprocess.run(
                        cmd, check=True, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300
                    )
                    elapsed = time.perf_counter() - start
                data = check(out, N, channel, traced=traced)
                stamp = [
                    data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")
                ]
                assert stamps.setdefault(order, stamp) == stamp
                times[out.name] = elapsed
                print(out.name, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
                (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        assert folder.name in ("traced", "stock")
        series(folder, folder.name == "traced")
    else:
        mode, direction, key = sys.argv[2:]
        assert mode in ("traced", "stock") and direction in SEQUENCES
        run(
            folder,
            "eager" if mode == "traced" else "plain-eager",
            channel=CHANNELS[key],
            cases=N,
            reverse=direction == "descending",
        )
