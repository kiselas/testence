"""Interleave full, fresh pytest processes with and without a service context."""

import json
import os
import shutil
import statistics
import subprocess
import sys
import zipfile
from pathlib import Path
from time import perf_counter_ns

from testence._process import run_owned
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun

BASE = "65c808906ce2129a23c6baf8376b4a7ef571e032"
HERE = Path(__file__).resolve().parent
CASES = ("first", "broken", "last")


def prepare(root):
    root.mkdir()
    source = root / "base.zip"
    subprocess.run(
        ["git", "archive", "--format=zip", "-o", str(source), BASE, "src/testence"], check=True
    )
    with zipfile.ZipFile(source) as package:
        package.extractall(root / "before")
    shutil.copytree(root / "before", root / "after")
    for path in ("src/testence/engine/playwright_cdp.py", "src/testence/pytest_plugin.py"):
        shutil.copyfile(path, root / "after" / path)


def verify(project, before):
    (folder,) = (project / "runs").iterdir()
    loaded = LoadedRun.from_directory(folder)
    assert not loaded.integrity_errors
    events = list(read_serial_ledger(folder))
    assert events[-1]["kind"] == "run.end" and events[-1]["exit_code"] == 1
    nodes = [f"test_owner.py::test_worker[{case}]" for case in CASES]
    assert [e["nodeid"] for e in events if e["kind"] == "test.start"] == nodes
    assert [(e["nodeid"], e["status"]) for e in events if e["kind"] == "test.end"] == list(
        zip(nodes, ("passed", "failed", "passed"), strict=True)
    )
    assert all((project / (k + ".checked")).is_file() for k in CASES)
    for i, node in enumerate(nodes):
        steps = [e["status"] for e in events if e["kind"] == "step.end" and e["test"] == node]
        assert steps == ["ok", "ok", "ok", "fail" if i == 1 else "ok"], steps
        (ops,) = [e["by_op"] for e in events if e["kind"] == "test.waits" and e["test"] == node]
        for op, count in (("goto", 1), ("click", 1), ("expect_text", 2)):
            row = ops[op]
            assert row["n"] == count
            expected = {"ok": 1, "failed": 1} if i == 1 and op == "expect_text" else {"ok": count}
            assert {k: v["n"] for k, v in row["outcomes"].items()} == expected

    def times(phase, tests=False):
        rows = [
            e for e in events if e.get("lifecycle_phase") == phase and bool(e.get("test")) is tests
        ]
        assert all(e["ok"] is True for e in rows)
        if tests:
            assert [e["test"] for e in rows] == nodes
        return [e["duration_ms"] for e in rows]

    for phase in (
        "context.create",
        "context.configure",
        "context.close",
        "page.create",
        "page.observers",
    ):
        assert len(times(phase)) == int(before)
        assert len(times(phase, True)) == 3
    for phase in ("driver.start", "browser.launch", "browser.process_close", "driver.stop"):
        assert len(times(phase)) == 1
    (start,) = times("browser.worker_start")
    (stop,) = times("browser.worker_close")
    first, second, last = times("context.fresh", True)
    return dict(start=start, first=first, ready=start + first, later=second + last, stop=stop)


def trial(root, pair, arm):
    project = root / f"{pair}-{arm}"
    project.mkdir()
    shutil.copyfile(HERE / "owner_consumer.py", project / "test_owner.py")
    settings = dict(
        auth="none",
        base_url="http://127.0.0.1:15166",
        extra={"viewport": {"width": 980, "height": 720}},
    )
    (project / "testence.json").write_text(json.dumps(settings), encoding="utf-8")
    (project / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    src = root / arm / "src"
    env = dict(
        os.environ,
        S8300_PACKAGE=str(src / "testence"),
        S8300_CONTEXTS="2" if arm == "before" else "1",
        PYTHONPATH=os.pathsep.join((str(src), str(HERE))),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        TESTENCE_DEBUG_PORT="0",
    )
    args = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "testence.pytest_plugin",
        "--testence-headless",
        "--testence-browser-reuse",
        "-q",
        "--tb=short",
        "-p",
        "no:cacheprovider",
        "--basetemp=tmp",
    ]
    begin = perf_counter_ns()
    result = run_owned(args, cwd=project, env=env, timeout=90, output_limit=12000)
    wall = (perf_counter_ns() - begin) / 1e6
    assert not result.timed_out and result.returncode == 1
    return dict(wall=wall, **verify(project, arm == "before"))


def main(root):
    prepare(root)
    pairs = []
    for i in range(10):
        order = ("before", "after") if i % 2 == 0 else ("after", "before")
        row = {arm: trial(root, i, arm) for arm in order}
        pairs.append(row)
        with (root / f"{i}.json").open("x", encoding="utf-8") as file:
            json.dump(row, file)
        print(i, *(round(row[k]["wall"], 2) for k in ("before", "after")), flush=True)
    for key in pairs[0]["before"]:
        a, b = ([r[arm][key] for r in pairs] for arm in ("before", "after"))
        delta = [x - y for x, y in zip(a, b, strict=True)]
        print(
            key,
            *(round(statistics.median(xs), 2) for xs in (a, b, delta)),
            sum(t > 0 for t in delta),
            round(sum(a), 2),
            round(sum(b), 2),
            round(100 * sum(delta) / sum(a), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
