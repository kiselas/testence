"""Group classification is based on exception objects, never traceback text."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from testence.dsl.steps import StepFailed
from testence.evidence import RUN_ID_ENV
from testence.export import LoadedRun, export_run
from testence.metrics import load_run
from testence.oracle import OracleFailed, OracleInconclusive
from testence.pytest_plugin import _error_kind
from tests.owned_pytest import run_pytest

if sys.version_info < (3, 11):
    from exceptiongroup import BaseExceptionGroup, ExceptionGroup


def mismatch():
    return OracleFailed("comparison", [{"field": "status"}], oracle_kind="custom")


@pytest.mark.parametrize(
    ("other", "kind"),
    [
        (mismatch(), "oracle"),
        (StepFailed("button", AssertionError()), "assertion"),
        (pytest.fail.Exception("not enabled"), "assertion"),
        (OracleInconclusive("missing source"), "infrastructure"),
        (TimeoutError(), "infrastructure"),
        (ConnectionError(), "infrastructure"),
        (ValueError("testence.oracle.OracleFailed"), "test_code"),
        (ExceptionGroup("mixed", [ConnectionError(), KeyError()]), "test_code"),
    ],
)
@pytest.mark.parametrize("reverse", [True, False])
def test_error_group_classification_is_order_independent(other, kind, reverse):
    first = StepFailed("review", ExceptionGroup("two", [mismatch(), mismatch()]))
    errors = [first, other]
    exc = BaseExceptionGroup("nested", errors[::-1] if reverse else errors)
    assert _error_kind(exc) == kind
    assert _error_kind(StepFailed("submit", exc)) == kind


def test_messages_and_unrelated_exceptions_property_are_not_trusted():
    class PretendGroup(Exception):
        @property
        def exceptions(self):
            raise AssertionError("not a real group")

    assert _error_kind(PretendGroup("ExceptionGroup: OracleFailed")) == "test_code"
    assert _error_kind(None) == "test_code"


def test_invalid_wrapper_loop_cannot_hide_behind_product_failures():
    step = StepFailed("wrapped", mismatch())
    group = ExceptionGroup("cycle", [step, mismatch()])
    step.cause = group
    assert _error_kind(group) == "test_code"
    step.cause = step
    assert _error_kind(step) == "test_code"


def test_shared_exceptions_are_not_cycles():
    problem = mismatch()
    child = ExceptionGroup("pair", [problem, problem])
    assert _error_kind(ExceptionGroup("root", [child, child])) == "oracle"


def test_nested_shared_groups_do_not_recurse_or_expand_exponentially():
    exc = mismatch()
    for _ in range(1200):
        exc = ExceptionGroup("branch", [exc, exc])
    assert _error_kind(exc) == "oracle"


CASES = """
import sys
import pytest
from testence.oracle import OracleFailed, OracleInconclusive, verify
if sys.version_info < (3, 11):
    from exceptiongroup import ExceptionGroup

def mismatch():
    return OracleFailed("stock", [{"field":"quantity"}], oracle_kind="custom")

@pytest.mark.testence(plan="stock.json", case_id="stock", claims=["items"])
def test_two_checks(testence_writer, request):
    mismatches = []
    for field in ("count", "total"):
        try:
            verify(testence_writer, request.node.nodeid, field, {field: 2}, {field: 0},
                   oracle_kind="custom", claim_id="items", assertion_id=field)
        except OracleFailed as error:
            mismatches.append(error)
    raise ExceptionGroup("two checks", mismatches)

def test_bad_fixture():
    raise ExceptionGroup("service", [mismatch(), OracleInconclusive("no source")])

def test_bug():
    raise ExceptionGroup("OracleFailed", [ValueError("bad fixture"), mismatch()])

def test_ui_and_oracle():
    raise ExceptionGroup("both", [mismatch(), AssertionError("wrong title")])
"""


def test_groups_through_pytest_junit_and_allure(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    plan = {
        "schema": "testence/planspec/2",
        "id": "inventory",
        "title": "Inventory",
        "project_id": "audit",
        "scenarios": [{"id": "stock", "title": "Stock", "claims": ["items"]}],
        "claims": [{"id": "items", "statement": "Two quantities match", "oracles": ["custom"]}],
        "assertions": [
            {"id": k, "claim_id": "items", "oracle": "custom"} for k in ("count", "total")
        ],
    }
    (project / "stock.json").write_text(json.dumps(plan))
    (project / "test_group.py").write_text(CASES, encoding="utf-8")
    runs = tmp_path / "runs"
    env = {
        k: v for k, v in os.environ.items() if k != RUN_ID_ENV and not k.startswith("PYTEST_XDIST")
    }
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-q",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(project),
            "--testence-runs-root",
            str(runs),
        ],
        cwd=project,
        env=env,
    )
    assert result.returncode == 1, result.stdout
    (folder,) = runs.iterdir()
    run = LoadedRun.from_events(load_run(folder))
    assert not run.integrity_errors
    checks = [(e["assertion_id"], e["outcome"]) for e in run.events if e["kind"] == "assertion"]
    assert checks == [("count", "failed"), ("total", "failed")]
    assert next(t for t in run.tests if t.case_id == "stock").assurance == "violated"
    expected = {
        "test_two_checks": "oracle",
        "test_bad_fixture": "infrastructure",
        "test_bug": "test_code",
        "test_ui_and_oracle": "assertion",
    }
    assert len(run.tests) == len(expected)
    assert all(t.status == "failed" and t.assurance != "verified" for t in run.tests)
    assert {t.nodeid.split("::")[-1]: t.error_kind for t in run.tests} == expected
    xml = export_run(folder, "junit", tmp_path / "junit")[0]
    cases = {e.attrib["name"]: e for e in ET.parse(xml).iter("testcase")}
    out = tmp_path / "allure"
    export_run(folder, "allure", out)
    records = [json.loads(path.read_text(encoding="utf-8")) for path in out.glob("*-result.json")]
    statuses = {r["fullName"].rsplit("#", 1)[-1]: r["status"] for r in records}
    assert cases.keys() == statuses.keys() == expected.keys()
    for test, kind in expected.items():
        product = kind in {"oracle", "assertion"}
        entry = cases[test].find("failure" if product else "error")
        assert entry is not None and entry.get("type") == kind
        assert statuses[test] == ("failed" if product else "broken")
