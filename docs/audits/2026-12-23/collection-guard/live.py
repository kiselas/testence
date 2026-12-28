"""Exercise the actual pytest plugin and xdist scheduling barrier on local Chromium."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

from testence.ci import evaluate_ci
from testence.export import LoadedRun
from testence.identity import variant_id
from testence.metrics import load_run
from tests.test_variant_collection import run

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "variant-inventory"))
from exercise import PLAN, SETTINGS, write  # noqa: E402

SOURCE = '''
import json
import os
from pathlib import Path
from urllib.parse import quote

import pytest
from testence.engine import Target

widths = json.loads(Path("widths.json").read_text())
if os.environ.get("PYTEST_XDIST_WORKER") == "gw1" and os.environ.get("SWAP_WIDTHS"):
    widths.reverse()

@pytest.mark.parametrize("width",widths,ids=[f"v{i}" for i in range(len(widths))])
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["visible"])
def test_save(ex,width,testence_control):
    broken = testence_control is not None and testence_control.name == "drop-save"
    handler = "" if broken else """onclick="document.querySelector('output').textContent='Saved'" """
    html = (
        f'<main style="width:{width}px"><button {handler}>Save</button>'
        '<output data-testid="message">Waiting</output></main>'
    )
    ex.goto("data:text/html," + quote(html))
    message = Target("testid","message")
    ex.expect_text(message,"Waiting")
    ex.click(Target("role","button",name="Save"))
    ex.expect_text(message,"Saved",claim_id="visible",assertion_id="a.visible")
'''
HOOK = """
import os
from pathlib import Path

import testence.variant_collection as check

original = check.load_inventory

def counted(*args, **kwargs):
    # File creation must succeed once, in the controller, across four workers.
    assert "PYTEST_XDIST_WORKER" not in os.environ
    Path("inventory-read").touch(exist_ok=False)
    return original(*args, **kwargs)

check.load_inventory = counted

def pytest_runtest_setup(item):
    Path("started").touch()
    if Path("reject").exists():
        raise AssertionError("rejected collection reached setup")
"""


def variant(width):
    return variant_id({"width": width})[0]


def expected(widths):
    return dict(
        schema="testence/variant-inventory/1",
        project_id="shop",
        bindings=[
            dict(
                plan_id="shop.save",
                case_id="save",
                variant_id=variant(w),
                claim_id="visible",
                controls=["drop-save"],
            )
            for w in widths
        ],
    )


def check_observations(events, negative):
    starts = Counter(e["proof_id"] for e in events if e["kind"] == "test.start")
    assert starts and all(count == 1 for count in starts.values())
    checks = [e for e in events if e["kind"] == "assertion"]
    assert Counter(e["proof_id"] for e in checks) == starts
    for check in checks:
        assert check["claim_id"] == "visible" and check["assertion_id"] == "a.visible"
        assert check["oracle_kind"] == "ui" and check["expected"]["text"] == "Saved"
        assert check["outcome"] == ("failed" if negative else "passed")
    assert not any(e["kind"] in {"api.request", "native.used"} for e in events)
    if negative:
        mismatches = Counter(
            e["proof_id"]
            for e in events
            if e["kind"] == "step.end"
            and "Waiting" in str(e.get("error"))
            and "Saved" in str(e["error"])
        )
        assert mismatches == starts


def trial(root, case):
    path = root / case
    path.mkdir()
    live = case in {"green", "negative", "partial"}
    population = list(range(300, 312)) if live else list(range(300, 1300))
    write(path / "expected.json", expected(population[:1] if case == "partial" else population))
    write(path / "plan.json", PLAN)
    write(path / "testence.json", SETTINGS)
    (path / "test_form.py").write_text(SOURCE, encoding="utf-8")
    (path / "conftest.py").write_text(HOOK, encoding="utf-8")
    flags = ["--testence-headless", "--testence-browser-reuse", "--dist", "load"]
    if not live:
        (path / "reject").touch()
    if case == "replaced":
        population[500] = 1400
    elif case == "duplicate":
        population[500] = 799
    elif case == "partial":
        flags.append("test_form.py::test_save[v0]")
    elif case == "negative":
        flags.extend(["--testence-control", "drop-save"])
    write(path / "widths.json", population)
    start = perf_counter()
    code, output = run(path, *flags, workers=4, swap=case == "reordered")
    seconds = round(perf_counter() - start, 3)
    (path / "pytest.log").write_text(output, encoding="utf-8")
    (directory,) = (path / "runs").iterdir()
    assert (path / "inventory-read").is_file()
    if not live:
        assert code == 4 and not (path / "started").exists(), (case, code)
        rows = [
            json.loads(line)
            for line in (directory / "run.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        (error,) = [e["error"] for e in rows if e["kind"] == "collection.error"]
        assert rows[-1]["exit_code"] == 4 and rows[-1]["collection_errors"] == 1
        if case == "reordered":
            assert "different variant bindings" in error
        else:
            assert "missing (1)" in error and variant(800) in error
            assert ("unexpected (1)" in error) == (case == "replaced")
            if case == "replaced":
                assert variant(1400) in error
        print(case, directory.name, seconds, code, "no setup", flush=True)
        return
    assert code == int(case == "negative"), (case, code)
    result = LoadedRun.from_events(load_run(directory), directory)
    assert not result.integrity_errors
    starts = [e for e in result.events if e["kind"] == "test.start"]
    split = Counter(e["worker"] for e in starts)
    assert len(split) == (1 if case == "partial" else 4)
    assert len(result.tests) == len(starts) == (1 if case == "partial" else 12)
    status = ("failed", "violated") if case == "negative" else ("passed", "verified")
    assert all((t.status, t.assurance) == status for t in result.tests)
    assert {t.variant_id for t in result.tests} == {
        variant(w) for w in (population[:1] if case == "partial" else population)
    }
    clicks = [
        e
        for e in result.events
        if e["kind"] == "step.end"
        and e.get("operation", {}).get("method") == "click"
        and e["status"] == "ok"
    ]
    assert Counter(e["proof_id"] for e in clicks) == Counter(e["proof_id"] for e in starts)
    check_observations(result.events, case == "negative")
    print(case, directory.name, seconds, code, dict(split), *status, flush=True)
    return directory


def main(root):
    root.mkdir()
    for case in ("replaced", "duplicate", "reordered", "partial"):
        trial(root, case)
    green = trial(root, "green")
    negative = trial(root, "negative")
    receipt = evaluate_ci(
        run_dir=green,
        run_id=green.name,
        test_exit=0,
        quality_mode="proven",
        ui_plan=root / "green/plan.json",
        negative_runs=[negative],
        variant_inventory=root / "green/expected.json",
    )
    write(root / "receipt.json", receipt)
    assert receipt["final_exit"] == 0
    proof = receipt["quality"]["negative_proof"]["variants"]
    assert proof["counts"]["proven"] == len(proof["bindings"]) == 12
    print("verified 12 bindings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
