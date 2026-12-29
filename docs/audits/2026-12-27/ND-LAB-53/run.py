"""Paired snapshots of the same four-worker Save matrix, including known failures."""

import io
import json
import os
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB52 = HERE.parent / "ND-LAB-52"
sys.path.insert(0, str(LAB52))
from matrix import check, read  # noqa: E402
from verify_matrix import NEW, compare, inspect, read_raw_run, review  # noqa: E402

REVISIONS = {"base": "3f367a6", "new": "ba7612e"}


def capture(root):
    root.mkdir()
    for label, revision in REVISIONS.items():
        raw = subprocess.check_output(
            [
                "git",
                "archive",
                "--format=zip",
                revision,
                "src",
                "bench/session_scale.py",
                "bench/persistence_proof.py",
            ]
        )
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.extractall(root / label)
    for script in ("persistence_proof.py", "session_scale.py"):
        assert (root / "base/bench" / script).read_bytes() == (
            root / "new/bench" / script
        ).read_bytes()
    options = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{(LAB52 / "launch.cjs").as_posix()}"'
    )
    times = {key: [] for key in REVISIONS}
    for i in range(6):
        for label in list(REVISIONS)[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{label}"
            source = root / label
            cmd = [
                sys.executable,
                "-B",
                str(source / "bench/persistence_proof.py"),
                "--channel",
                "chromium",
                "--out",
                str(out),
                "--group",
                "all",
            ]
            env = dict(
                os.environ, LAB52_DIR=str(out), NODE_OPTIONS=options, PYTHONPATH=str(source / "src")
            )
            with out.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    cmd, check=True, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=300
                )
                elapsed = time.perf_counter() - start
            data = check(out, "full")
            times[label].append(elapsed)
            print(out.name, round(elapsed, 4), sum(data["reads"].values()), flush=True)
            (root / "times.json").write_text(json.dumps(times))


def analyze(root):
    times = read(root / "times.json")
    assert set(times) == set(REVISIONS) and all(len(v) == 6 for v in times.values())
    baseline = None
    for i in range(6):
        pair = []
        for label in REVISIONS:
            out = root / f"p{i}-{label}"
            data = check(out, "full")
            _, timing, work = inspect(out, NEW, mixed=True)
            pair.append(timing)
            details, _ = review(out, data)
            signature = (
                work,
                details,
                (out / "plan.json").read_bytes(),
                (out / "test_save.py").read_bytes(),
            )
            if baseline is None:
                baseline = signature
            assert baseline == signature
            # Verify which implementation the subprocess actually used.
            events = read_raw_run(out / "runs" / data["id"])
            linked = set()
            for e in events:
                if e["kind"] not in ("oracle", "assertion"):
                    continue
                link = e.get("persistence") or {}
                if link.get("calls", 0) > 1:
                    linked.add(e["test"].split("[")[-1][:-1])
                    assert (
                        ("first_read_id" in link)
                        == ("first_read_digest" in link)
                        == (label == "new")
                    )
            assert {"delayed", "stable"} <= linked
        workload = compare(*pair)["workload"]
        assert workload["wall_change_pct"] is None
        assert set(workload["differences"]) <= {"polling"}
        print(i, workload["differences"], workload["before"]["issues"], workload["after"]["issues"])
    a, b = times["base"], times["new"]
    delta = [y - x for x, y in zip(a, b, strict=True)]
    print("median", statistics.median(a), statistics.median(b), "sum", sum(a), sum(b))
    print("paired", statistics.median(delta), "wins", sum(d < 0 for d in delta))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        capture(folder)
    else:
        assert sys.argv[2:] == ["review"]
        analyze(folder)
