"""Cross Chromium executable and optional loopback debugger in isolated pytest processes."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from close_compare import STEPS, audit
from owner_pairs import HERE, verify

import testence
from testence._process import run_owned
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun
from testence.variant_comparison import compare_all

ARMS = ("full-port", "full-pipe", "shell-port", "shell-pipe")
ORDER = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
PLAN = {
    "schema": "testence/planspec/2",
    "id": "shop.record",
    "project_id": "shop",
    "title": "Record confirms save",
    "claims": [{"id": "visible", "statement": "Record changes Ready to Saved", "oracles": ["ui"]}],
    "assertions": [{"id": "a.visible", "claim_id": "visible", "oracle": "ui", "expected": "Saved"}],
    "scenarios": [{"id": "save", "title": "Record", "claims": ["visible"]}],
    "x-testence-ui": {
        "a.visible": {
            "check": "expect_text",
            "target": "testid='message'",
            "actions": [{"method": "click", "target": "role='button' name='Record'"}],
        }
    },
}


def project(folder, record):
    folder.mkdir()
    shutil.copyfile(HERE / "launch_consumer.py", folder / "test_owner.py")
    (folder / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    settings = dict(
        project_id="shop",
        auth="none",
        base_url="http://127.0.0.1:15166",
        extra={"viewport": {"width": 980, "height": 720}},
    )
    if record:
        settings["evidence"] = {"trace": "on", "video": "on"}
        settings["extra"]["emulation"] = dict(
            locale="ru-RU", timezone_id="Europe/Moscow", device_scale_factor=2
        )
    for file, value in (("testence.json", settings), ("plan.json", PLAN)):
        (folder / file).write_text(json.dumps(value), encoding="utf-8")


def check_recordings(ledger, events):
    traces = list(ledger.rglob("trace.zip"))
    videos = list(ledger.rglob("*.webm"))
    assert len(traces) == len(videos) == len({p.parent for p in traces}) == 3
    expected = []
    for end in (e for e in events if e["kind"] == "test.end"):
        entries = end["recordings"]
        assert [x["kind"] for x in entries] == ["trace", "video"]
        paths = [ledger / x["path"] for x in entries]
        assert paths[0].parent == paths[1].parent
        expected.extend(paths)
    assert sorted(expected) == sorted(traces + videos)
    for path in traces:
        with zipfile.ZipFile(path) as trace:
            assert trace.testzip() is None and trace.read("trace.trace")
    for path in videos:
        with path.open("rb") as stream:
            assert stream.read(4) == bytes.fromhex("1a45dfa3") and path.stat().st_size > 1000


def trial(folder, arm, smoke, configured, record):
    project(folder, record)
    package = Path(testence.__file__).resolve().parent
    env = dict(
        os.environ,
        S8300_PACKAGE=str(package),
        S8305_ARM=arm,
        S8305_PROBE=str(int(smoke)),
        S8301_CHANNELS="1",
        S8305_CONFIGURED=str(int(configured)),
        S8305_RECORD=str(int(record)),
        TESTENCE_BROWSER_CHANNEL="chromium-headless-shell"
        if configured and arm.startswith("shell")
        else "chromium",
        PYTHONPATH=os.pathsep.join((str(package.parent), str(HERE))),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        TESTENCE_DEBUG_PORT="0",
    )
    args = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "testence.pytest_plugin",
        "-p",
        "launch_plugin",
        "--testence-headless",
        "--testence-browser-reuse",
        "-q",
        "--tb=short",
        "-p",
        "no:cacheprovider",
        "--basetemp=tmp",
    ]
    start = perf_counter_ns()
    result = run_owned(args, cwd=folder, env=env, timeout=90, output_limit=12000)
    wall = (perf_counter_ns() - start) / 1e6
    (folder / "pytest.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 1 and not result.timed_out
    timing = verify(folder, False)
    (ledger,) = (folder / "runs").iterdir()
    loaded = LoadedRun.from_directory(ledger)
    assert [(t.status, t.assurance) for t in loaded.tests] == [
        ("passed", "verified"),
        ("failed", "violated"),
        ("passed", "verified"),
    ]
    events = read_serial_ledger(ledger)
    if record:
        check_recordings(ledger, events)
    assert [
        e["outcome"]
        for e in events
        if e["kind"] == "assertion"
        and e["claim_id"] == "visible"
        and e["assertion_id"] == "a.visible"
        and e["oracle_kind"] == "ui"
    ] == ["passed", "failed", "passed"]
    assert not any(e.get("lifecycle_phase") == "close.deadline_exceeded" for e in events)
    rows = [
        (e["lifecycle_phase"], e["duration_ms"], e["ok"])
        for e in events
        if e.get("nested_in") == "browser.worker_close" and e.get("lifecycle_phase") in STEPS
    ]
    spans = audit(folder, rows, browser_only=True)
    (launch,) = [e["duration_ms"] for e in events if e.get("lifecycle_phase") == "browser.launch"]
    info = json.loads((folder / "process.json").read_text(encoding="utf-8"))
    (launch_info,) = json.loads((folder / "launches.json").read_text(encoding="utf-8"))
    assert launch_info["ports"] == int(arm.endswith("port"))
    executable = launch_info["executable"]
    if arm.startswith("full"):
        assert executable == "chrome.exe"
    else:
        assert executable in {"chrome-headless-shell.exe", "headless_shell.exe"}
    print(folder.name, executable, info["version"], round(wall, 2), ledger.name, flush=True)
    return ledger, dict(
        wall=wall, launch=launch, **timing, **{k: v / 1e6 for k, v in spans.items()}
    )


def summary(samples):
    for arm in samples[0]:
        print(arm, "median / max ms")
        for key in ("launch", "ready", "exit", "pipes", "total", "wall"):
            values = [row[arm][key] for row in samples]
            print(key, round(median(values), 3), round(max(values), 3))
    for left, right in ((0, 1), (2, 3), (0, 2), (1, 3)):
        if ARMS[left] not in samples[0] or ARMS[right] not in samples[0]:
            continue
        print(ARMS[left], "to", ARMS[right], "median saved / wins / total saved %")
        for key in ("launch", "ready", "exit", "pipes", "total", "wall"):
            a, b = ([row[ARMS[i]][key] for row in samples] for i in (left, right))
            diffs = [x - y for x, y in zip(a, b, strict=True)]
            print(
                key,
                round(median(diffs), 3),
                sum(d > 0 for d in diffs),
                round(100 * sum(diffs) / sum(a), 2),
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--configured", action="store_true")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir()
    folders = []
    baseline = None
    samples = []
    order = ((0, 1, 2, 3),) if args.smoke else ORDER * 2
    if args.configured:
        order = ((0, 2),) if args.smoke else ((0, 2), (2, 0)) * 4
    for i, block in enumerate(order):
        row = {}
        for index in block:
            arm = ARMS[index]
            folder = root / f"{i}-{arm}"
            folders.append(folder)
            ledger, row[arm] = trial(folder, arm, args.smoke, args.configured, args.record)
            baseline = baseline or ledger
            report = compare_all(baseline, ledger)
            assert not report["changed"] and report["variants"]["retained"] == 3
            assert report["assertions"]["current"]["observed"] == 3
        samples.append(row)
        (root / f"{i}.json").write_text(json.dumps(row), encoding="utf-8")
    node = Path(sys.executable).parents[1] / "Lib/site-packages/playwright/driver/node.exe"
    with (root / "signals.log").open("x", encoding="utf-8") as file:
        subprocess.run(
            [node, HERE / "channel_report.mjs", "single", *folders],
            stdout=file,
            check=True,
            timeout=30,
        )
    summary(samples)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
