"""An explicitly pinned collection must be complete before setup and xdist scheduling."""

import json
import os
import sys
from pathlib import Path

import pytest

from testence.evidence import RUN_ID_ENV
from testence.identity import variant_id
from tests.owned_pytest import run_pytest
from tests.test_ui_policy import plan

ROOT = Path(__file__).parents[1]
OPTION = "--testence-variant-inventory"
SOURCE = """
import os
import pytest

values = [1, 2, 3, 4]
if os.environ.get("PYTEST_XDIST_WORKER") == "gw1" and os.environ.get("SWAP_WIDTHS"):
    values.reverse()

@pytest.mark.parametrize("width",values,ids=["a","b","c","d"])
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["visible","stored"])
def test_case(width):
    assert width in values
"""


def inventory(widths):
    return {
        "schema": "testence/variant-inventory/1",
        "project_id": "shop",
        "bindings": [
            dict(
                plan_id="shop.save",
                case_id="save",
                variant_id=variant_id({"width": width})[0],
                claim_id=claim,
            )
            for width in widths
            for claim in ("visible", "stored")
        ],
    }


def project(path, data, source=SOURCE):
    (path / "plan.json").write_text(json.dumps(plan()))
    (path / "expected.json").write_text(json.dumps(data))
    (path / "testence.json").write_text(json.dumps({"project_id": "shop"}))
    (path / "test_example.py").write_text(source)
    (path / "conftest.py").write_text(
        'from pathlib import Path\ndef pytest_runtest_setup(item):\n    Path("setup").touch()\n'
    )


def run(root, *args, workers=0, swap=False, pinned=True):
    env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONPATH": str(ROOT / "src")}
    for name in (RUN_ID_ENV, "PYTEST_XDIST_WORKER", "SWAP_WIDTHS"):
        env.pop(name, None)
    flags = []
    if workers:
        pytest.importorskip("xdist")
        flags = ["-p", "xdist.plugin", "-n", str(workers)]
    if swap:
        env["SWAP_WIDTHS"] = "1"
    if pinned:
        flags.extend([OPTION, "expected.json"])
    proc = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "--rootdir",
            str(root),
            "-q",
            *flags,
            *args,
        ],
        cwd=root,
        env=env,
        timeout=90,
    )
    output = proc.stdout + proc.stderr
    assert "INTERNALERROR" not in output and "unrecognized arguments" not in output, output
    return proc.returncode, output


@pytest.mark.parametrize("workers", [0, 2])
def test_same_count_different_variants_stops_before_setup(tmp_path, workers):
    project(tmp_path, inventory((1, 2, 3, 5)))
    code, output = run(tmp_path, workers=workers)
    assert code == 4 and not (tmp_path / "setup").exists(), output
    for category, width in (("missing", 5), ("unexpected", 4)):
        assert f"{category} (2)" in output
        assert variant_id({"width": width})[0] in output
    (controller,) = (tmp_path / "runs").glob("*/run.jsonl")
    rows = [json.loads(line) for line in controller.read_text(encoding="utf-8").splitlines()]
    (failure,) = (e for e in rows if e["kind"] == "collection.error")
    assert "missing (2)" in failure["error"] and "unexpected (2)" in failure["error"]
    assert rows[-1]["kind"] == "run.end" and rows[-1]["collection_errors"] == 1
    assert rows[-1]["exit_code"] == 4


def test_identical_pytest_names_do_not_hide_a_different_mapping_on_one_worker(tmp_path):
    project(tmp_path, inventory(range(1, 5)))
    code, output = run(tmp_path, workers=2, swap=True)
    assert code == 4 and "different variant bindings" in output, output
    assert not (tmp_path / "setup").exists()


@pytest.mark.parametrize("workers", [0, 2])
def test_multiple_tests_can_contribute_to_the_same_binding(tmp_path, workers):
    project(
        tmp_path, inventory(range(1, 5)), SOURCE + "\n" + SOURCE.replace("test_case", "test_other")
    )
    code, output = run(tmp_path, workers=workers)
    assert code == 0 and "8 passed" in output, output
    assert (tmp_path / "setup").exists()


def test_independent_claims_can_be_split_across_tests(tmp_path):
    first = SOURCE.replace('["visible","stored"]', '["visible"]')
    other = SOURCE.replace("test_case", "test_other").replace('["visible","stored"]', '["stored"]')
    project(tmp_path, inventory(range(1, 5)), first + "\n" + other)
    code, output = run(tmp_path, "--collect-only")
    assert code == 0 and not (tmp_path / "setup").exists(), output


@pytest.mark.parametrize("change", ["foreign", "empty", "duplicate", "unreadable", "typo"])
def test_invalid_inventory_rejected_without_setup(tmp_path, change):
    data = inventory(range(1, 5))
    if change == "foreign":
        data["project_id"] = "other"
    if change == "empty":
        data["bindings"] = []
    if change == "duplicate":
        data["bindings"].append(data["bindings"][0])
    if change == "typo":
        data["other"] = 1
    project(tmp_path, data)
    if change == "unreadable":
        (tmp_path / "expected.json").unlink()
    code, output = run(tmp_path)
    assert code == 4 and "invalid variant inventory" in output, output
    assert not (tmp_path / "setup").exists()


def test_optional_or_unrepresented_claim_cannot_supply_required_binding(tmp_path):
    project(tmp_path, inventory(range(1, 5)), SOURCE.replace('["visible","stored"]', '["visible"]'))
    code, output = run(tmp_path)
    assert code == 4 and "missing (4)" in output and "/stored" in output, output
    assert not (tmp_path / "setup").exists()


def test_partial_collection_needs_its_own_scope(tmp_path):
    project(tmp_path, inventory(range(1, 5)))
    code, output = run(tmp_path, "test_example.py::test_case[a]", "--collect-only")
    assert code == 4 and "missing (6)" in output, output
    assert not (tmp_path / "setup").exists()


def test_flag_is_opt_in(tmp_path):
    project(tmp_path, inventory((1, 2, 3, 5)))
    code, output = run(tmp_path, pinned=False)
    assert code == 0 and "4 passed" in output, output


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (SOURCE.replace("plan.json", "absent.json"), "cannot read PlanSpec"),
        (SOURCE.replace("plan=", "tms=False,plan="), "tms must be a mapping"),
    ],
    ids=["missing-plan", "malformed-metadata"],
)
def test_original_contract_error_survives_inventory_check(tmp_path, source, message):
    project(tmp_path, inventory(range(1, 5)), source)
    code, output = run(tmp_path)
    assert code == 4 and not (tmp_path / "setup").exists(), output
    assert "invalid Testence contract" in output and message in output, output
    assert "inventory differs" not in output


def test_one_worker_with_invalid_metadata_blocks_scheduling(tmp_path):
    bad = 'tms=False if os.environ.get("PYTEST_XDIST_WORKER") == "gw1" else {},plan='
    project(tmp_path, inventory(range(1, 5)), SOURCE.replace("plan=", bad))
    code, output = run(tmp_path, workers=2)
    assert code == 4 and not (tmp_path / "setup").exists(), output
    assert "worker collection failed" in output and "inventory differs" not in output, output


@pytest.mark.parametrize("damage", ["absent", "truncated", "size", "shape"])
def test_missing_or_malformed_worker_report_is_a_usage_error(tmp_path, damage):
    from testence.variant_collection import VariantCollection

    class Node:
        config = type("Config", (), {"stash": pytest.Stash()})()

    node = Node()
    path = tmp_path / "worker.json"
    check = VariantCollection("expected.json")
    check.receipts[node] = path
    if damage != "absent":
        path.write_bytes({"truncated": b"[", "size": b"[]", "shape": b"[null]"}[damage])
    with pytest.raises(pytest.UsageError, match="variant bindings"):
        check.pytest_xdist_node_collection_finished(node, ["test.py::test_case"])
