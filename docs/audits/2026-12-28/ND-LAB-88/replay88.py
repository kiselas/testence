"""Time the same eight source journals independently of xdist and Chromium."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median


def controls(root, arm):
    from testence.contracts import load_plan
    from testence.metrics import load_run

    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tests"))
    from test_persistence import test_result_is_a_strict_leaf_inside_optional_groups as save
    from test_ui_together import test_snapshot_is_a_strict_leaf as group

    proof = root.parent / "tmp/proven/proof0/valid"
    joint = root.parent / "tmp/proven/joint0"
    (path,) = [
        p for p in (joint / "runs").iterdir() if p.is_dir() and not p.name.endswith("-collection")
    ]
    outcomes = []
    for test, fixture in (
        (save, (proof, load_run(proof / "runs/fresh-valid"))),
        (group, (load_plan(joint / "plan.json"), load_run(path))),
    ):
        (cases,) = [marker.args[1] for marker in test.pytestmark if marker.name == "parametrize"]
        for damage in cases:
            try:
                test(fixture, damage)
            except AssertionError:
                if arm == "check" or damage == "wrapper":
                    raise
                outcomes.append(False)
            else:
                assert arm == "check" or damage == "wrapper"
                outcomes.append(True)
    assert len(outcomes) == 12 and sum(outcomes) == (1 if arm == "base" else 12)


def measure(root, arm):
    import testence
    from testence.assurance import evaluate_attempt
    from testence.contracts import load_plan
    from testence.export import LoadedRun
    from testence.metrics import load_run
    from testence.ui_policy import ui_plan_errors_batch

    assert Path(testence.__file__).resolve().parents[1] == root / arm / "src"
    controls(root, arm)
    output = {}
    for group in ("valid", "all"):
        batch = []
        for i in range(4):
            path = root / group / f"p{i}-base"
            dest = path / "runs" / f"fresh-{path.name}"
            events = load_run(dest)
            data = LoadedRun.from_events(events, dest)
            results = json.loads((path / "result.json").read_bytes())["results"]
            assert not data.integrity_errors and len(data.tests) == len(results)
            attempts = []
            for test in data.tests:
                rows = [e for e in events if e.get("proof_id") == test.proof_id and e.get("test")]
                (terminal,) = [e for e in rows if e["kind"] == "test.end"]
                attempts.append((rows, terminal))
                state = evaluate_attempt(rows, terminal)
                assert (
                    state["assurance"] == test.assurance == results[test.nodeid.split("[")[-1][:-1]]
                )
            plan = load_plan(path / "plan.json")
            errors = ui_plan_errors_batch(data, [plan])[0]
            assert bool(errors) == (group == "all")
            if errors:
                assert any(
                    "[client-repair]" in e and "between click and fresh read" in e for e in errors
                )
                assert any("[shortcut]" in e and "one browser mutation" in e for e in errors)
            batch.append((attempts, data, plan))

        def evaluate():
            for attempts, data, plan in batch:
                for rows, terminal in attempts:
                    evaluate_attempt(rows, terminal)
                ui_plan_errors_batch(data, [plan])

        evaluate()
        count = 40
        wall, cpu = time.perf_counter_ns(), time.process_time_ns()
        for _ in range(count):
            evaluate()
        output[group] = [
            (time.perf_counter_ns() - wall) / (len(batch) * count * 1e6),
            (time.process_time_ns() - cpu) / (len(batch) * count * 1e6),
        ]
    print(json.dumps(output))


def series(root):
    pairs = []
    for i in range(6):
        pair = {}
        for arm in ("base", "check")[:: 1 if i % 2 == 0 else -1]:
            result = subprocess.check_output(
                [sys.executable, "-B", __file__, str(root), arm],
                env=dict(os.environ, PYTHONPATH=str(root / arm / "src")),
                timeout=90,
            )
            pair[arm] = json.loads(result)
        pairs.append(pair)
    with (root / "replay.json").open("x") as handle:
        json.dump(pairs, handle)
    for group in ("valid", "all"):
        for i, label in enumerate(("wall", "cpu")):
            a, b = [[pair[arm][group][i] for pair in pairs] for arm in ("base", "check")]
            d = [v - u for u, v in zip(a, b, strict=True)]
            print(
                group,
                label,
                *[round(x, 4) for x in (median(a), median(b), median(d), min(d), max(d))],
            )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(root)
    else:
        measure(root, sys.argv[2])
