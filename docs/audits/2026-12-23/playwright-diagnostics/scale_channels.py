"""Alternate two real Testence channels on one pinned four-worker UI population."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from launch_matrix import HERE, PLAN

import testence
from testence._process import run_owned
from testence.evidence.reader import read_pytest_shards
from testence.identity import variant_id
from testence.variant_comparison import compare_all

CHANNELS = {"full": "chromium", "shell": "chromium-headless-shell"}
WORKERS = {f"gw{i}" for i in range(4)}


def identity(index):
    return variant_id({"index": index})[0]


def write(folder, name, data):
    with (folder / name).open("x", encoding="utf-8") as file:
        json.dump(data, file)


def launch(folder, arm, count):
    folder.mkdir()
    (folder / "checks").mkdir()
    shutil.copyfile(HERE / "scale_consumer.py", folder / "test_scale.py")
    (folder / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    write(folder, "plan.json", PLAN)
    write(
        folder,
        "inventory.json",
        dict(
            schema="testence/variant-inventory/1",
            project_id="shop",
            bindings=[
                dict(
                    plan_id="shop.record",
                    case_id="save",
                    variant_id=identity(i),
                    claim_id="visible",
                )
                for i in range(count)
            ],
        ),
    )
    write(
        folder,
        "testence.json",
        dict(
            project_id="shop",
            auth="none",
            base_url="http://127.0.0.1:15166",
            timeout_ms=1500,
            extra=dict(
                viewport=dict(width=980, height=720),
                parallel=dict(enabled=True, accounts="isolated", cleanup="asserted-absence"),
            ),
        ),
    )
    env = dict(
        os.environ,
        PYTHONPATH=str(Path(testence.__file__).resolve().parents[1]),
        S8306_COUNT=str(count),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_BROWSER_CHANNEL=CHANNELS[arm],
    )
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "testence.pytest_plugin",
        "-p",
        "xdist.plugin",
        "-n",
        "4",
        "--dist",
        "load",
        "--testence-variant-inventory",
        "inventory.json",
        "--testence-headless",
        "--testence-browser-reuse",
        "-q",
        "--tb=short",
        "-p",
        "no:cacheprovider",
        "--basetemp=tmp",
    ]
    start = perf_counter()
    result = run_owned(command, cwd=folder, env=env, timeout=420, output_limit=32000)
    wall = perf_counter() - start
    (folder / "pytest.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 1 and not result.timed_out
    (ledger,) = (folder / "runs").iterdir()
    print(folder.name, ledger.name, round(wall, 3), flush=True)
    return ledger, wall


def p95(values):
    return sorted(values)[(95 * len(values) + 99) // 100 - 1]


def verify(ledger, count, wall):
    checks = ledger.parents[1] / "checks"
    assert {p.name for p in checks.iterdir()} == {str(i) for i in range(count)}
    events = read_pytest_shards(ledger)
    index = {identity(i): i for i in range(count)}
    proofs = set()
    by_variant = defaultdict(list)
    workers = Counter()
    for e in events:
        if e["kind"] in {"test.start", "step.end", "assertion", "test.end"}:
            i = index[e["variant_id"]]
            assert e["case_id"] == "save" and e["test"] == f"test_scale.py::test_worker[v{i}]"
            if e["kind"] in {"test.start", "test.end"}:
                assert e["nodeid"] == e["test"]
            by_variant[i].append(e)
    assert len(by_variant) == count
    for i, group in by_variant.items():
        broken = i % 250 == 17
        outcome = "failed" if broken else "passed"
        assert [e["kind"] for e in group] == [
            "test.start",
            "step.end",
            "step.end",
            "step.end",
            "assertion",
            "step.end",
            "test.end",
        ]
        assert [e["status"] for e in group if e["kind"] == "step.end"] == [
            "ok",
            "ok",
            "ok",
            "fail" if broken else "ok",
        ]
        (proof,) = {e["proof_id"] for e in group}
        assert proof and proof not in proofs
        proofs.add(proof)
        workers[group[0]["worker"]] += 1
        check = group[4]
        assert check["claim_id"] == "visible" and check["assertion_id"] == "a.visible"
        assert check["oracle_kind"] == "ui" and check["expected"] == dict(
            target="testid='message'", text="Saved", exact=True
        )
        assert check["outcome"] == group[-1]["status"] == outcome
        if broken:
            assert "Error" in group[-2]["error"] and "Saved" in group[-2]["error"]
        else:
            assert check["actual"]["matched"] is True
    assert workers.keys() == WORKERS
    metrics = {"wall_s": wall}
    attempts = [e["duration_ms"] for e in events if e["kind"] == "test.end"]
    metrics["attempt_p95"] = p95(attempts)
    for phase in (
        "browser.launch",
        "browser.process_close",
        "driver.stop",
        "page.create",
        "context.fresh",
        "context.close",
    ):
        rows = [e for e in events if e.get("lifecycle_phase") == phase]
        assert all(e["ok"] is True for e in rows)
        if phase.startswith(("context", "page")):
            assert len(rows) == count and all(e.get("test") for e in rows)
        else:
            assert Counter(e["worker"] for e in rows) == Counter(WORKERS)
        metrics[phase + "_p95"] = p95([e["duration_ms"] for e in rows])
    assert not any(e.get("lifecycle_phase") == "close.deadline_exceeded" for e in events)
    return metrics


def review(baseline, ledger, count):
    report = compare_all(baseline, ledger)
    assert not report["changed"] and report["variants"]["retained"] == count
    failures = len(range(17, count, 250))
    assert report["variants"]["current_outcomes"] == dict(passed=count - failures, failed=failures)
    summary = report["assertions"]["current"]
    assert summary["failed"] == failures and summary["observed"] == summary["required"] == count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir()
    count = 32 if args.smoke else 1000
    pairs = []
    baseline = None
    for i in range(1 if args.smoke else 4):
        row = {}
        paths = {}
        for arm in ("full", "shell") if i % 2 == 0 else ("shell", "full"):
            path, wall = launch(root / f"{i}-{arm}", arm, count)
            row[arm] = verify(path, count, wall)
            baseline = baseline or path
            review(baseline, path, count)
            paths[arm] = path
        write(root, f"{i}.json", row)
        args_cli = [
            sys.executable,
            "-m",
            "testence.cli",
            "timing",
            paths["full"],
            paths["shell"],
            "--json",
        ]
        doc = json.loads(subprocess.check_output(args_cli, timeout=120))
        diff = doc["workload"]["differences"]
        print("workload", diff, flush=True)
        assert not diff
        pairs.append(row)
    for key in pairs[0]["full"]:
        a, b = ([r[arm][key] for r in pairs] for arm in ("full", "shell"))
        print(
            key,
            [round(x, 3) for x in a],
            [round(x, 3) for x in b],
            "medians",
            round(median(a), 3),
            round(median(b), 3),
            "saved %",
            round(100 * (1 - sum(b) / sum(a)), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
