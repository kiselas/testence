"""Fresh xdist processes, a frozen warm-up and a known inventory. No browser."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from testence.metrics import load_run
from testence.timing_aggregate import load_aggregate

ROOT = Path(__file__).resolve().parents[1]
MODULE = """import time
import pytest

GROUP
@pytest.mark.parametrize("index",range(COUNT))
def test_item(testence_settings,index):
    time.sleep(SECONDS)
    assert 0 <= index < COUNT
"""


def generate(project, layout):
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "testence.json").write_text('{"project_id":"schedule-scale"}')
    if layout == "pairs":
        sizes = [2] * 24
        delays = [0.02] * 16 + [0.09, 0.12, 0.17, 0.22, 0.38, 0.45, 0.65, 1.35]
    else:
        sizes = [20] * 50
        delays = [0.003] * 50
        if layout in ("tail", "mixed"):
            delays[-3:] = [0.12] * 3
        if layout == "groups":
            delays[-4:] = [0.12] * 4
    expected = {}
    for i, (count, delay) in enumerate(zip(sizes, delays, strict=True)):
        name = f"test_work_{i:03d}.py"
        mark = "" if layout in ("tail", "uniform", "mixed") else f'@pytest.mark.xdist_group("g{i}")'
        outlier = layout == "mixed" and i == len(sizes) - 1
        source = (
            MODULE.replace("GROUP", mark)
            .replace("COUNT", str(count))
            .replace(
                "SECONDS", f"3.0 if index == {count - 1} else {delay}" if outlier else str(delay)
            )
        )
        (project / name).write_text(source, encoding="utf-8")
        for j in range(count):
            expected[f"{name}::test_item[{j}]"] = (
                i,
                3.0 if outlier and j == count - 1 else delay,
                j,
            )
    return expected


def run(root, project, layout, expected, arm, i, source):
    out = root / f"{arm}-{i}"
    out.mkdir()
    rid = f"sched-{layout}-{arm}-{i}"
    runs = out / "runs"
    if i:
        shutil.copytree(root / "warm-0" / "runs", runs)
    grouped = layout in ("groups", "pairs")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-n",
        "4",
        "--dist",
        "loadgroup" if grouped else "load",
    ]
    if arm not in ("warm", "default"):
        cmd += ["--testence-schedule", "longest-first" if arm == "cap" else arm]
    if arm == "cap":
        cmd += ["--maxschedchunk=1"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
    env.update(
        PYTHONPATH=str(source.resolve()),
        PYTEST_ADDOPTS="",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_RUNS_ROOT=str(runs),
        TESTENCE_RUN_ID=rid,
    )
    started = time.perf_counter()
    with (out / "pytest.log").open("w") as log:
        proc = subprocess.run(
            cmd, cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300
        )
    seconds = round(time.perf_counter() - started, 3)
    assert proc.returncode == 0, out / "pytest.log"
    path = runs / rid
    report = load_aggregate(path)
    assert (
        not report["issues"] and len(report["workers"]) == 4 and report["attempts"] == len(expected)
    )
    events = load_run(path)
    ends = [e for e in events if e["kind"] == "test.end"]
    assert Counter(e["nodeid"] for e in ends) == Counter(expected.keys())
    assert all(e["status"] == "passed" and not e.get("rerun") for e in ends)
    ids = sorted((e["nodeid"], e["case_id"], e["variant_id"]) for e in ends)
    assert len({(c, v) for _, c, v in ids}) == len(expected)
    digest = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
    slow = Counter()
    sums = Counter()
    owners = defaultdict(set)
    order = defaultdict(list)
    for e in ends:
        module, delay, index = expected[e["nodeid"]]
        worker = e["worker"]
        owners[module].add(worker)
        order[module].append(index)
        sums[worker] += e["duration_ms"]
        slow[worker] += int(delay >= 0.1)
    if grouped:
        assert all(len(ws) == 1 for ws in owners.values())
        assert all(seq == list(range(len(seq))) for seq in order.values())
    workers = report["workers"]
    result = dict(
        id=rid,
        arm=arm,
        pair=i,
        seconds=seconds,
        ids_sha256=digest,
        tests=len(ends),
        heavy_per_worker=sorted(slow.values()),
        max_worker_ms=round(max(sums.values()), 1),
        finish_gap_ms=max(w["finished_before_last_ms"] for w in workers),
        outside_attempt_ms=report["outside_attempt_ms"],
        wall_ms=report["wall_ms"],
        split_modules=sum(len(ws) > 1 for ws in owners.values()),
    )
    (out / "timing.json").write_text(json.dumps(report, indent=2))
    print(rid, seconds, result["heavy_per_worker"], result["finish_gap_ms"], flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--layout", choices=("tail", "uniform", "groups", "pairs", "mixed"), required=True
    )
    parser.add_argument(
        "--arms",
        nargs="+",
        choices=("default", "longest-first", "cap", "balanced"),
        default=["default", "longest-first", "balanced"],
    )
    parser.add_argument("--pairs", type=int, default=3)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    project = root / "project"
    expected = generate(project, args.layout)
    rows = []
    for i in range(args.pairs + 1):
        offset = (i - 1) % len(args.arms)
        arms = ["warm"] if not i else args.arms[offset:] + args.arms[:offset]
        for arm in arms:
            row = run(root, project, args.layout, expected, arm, i, args.source)
            rows.append(row)
            assert len({r["ids_sha256"] for r in rows}) == 1
            (root / "result.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
