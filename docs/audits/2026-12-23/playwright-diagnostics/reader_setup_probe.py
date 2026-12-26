"""Run the actual scheduling hooks on isolated, disposable pytest items with fake readers."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

SUPPORT = """
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import loyalty_plugin as target

sys.modules["stand"] = SimpleNamespace(service_environment=None)
sys.modules["stand.service_environment"] = SimpleNamespace(require_local_services=lambda: None)
sys.modules["loyalty_guard"] = SimpleNamespace(guest=None)

def launch(stack, item, stats):
    role=target.CASES[item.name]
    with Path("starts").open("a") as out:
        print(role,file=out)
    stack.callback(Path(role + "-closed").touch)
    if os.environ["CONTROL"] == role:
        raise LookupError("launch failed for "+role)
    def opened(phone):
        Path(role + "-opened").touch()
        return lambda: role
    return opened

target.launch = launch
"""

ITEMS = """
import os
import pytest
import loyalty_guard

@pytest.fixture(autouse=True)
def testence_engine(request):
    if request.node.name == 'test_loyalty_spend' and os.environ['CONTROL']=='fixture':
        raise ValueError('initial setup failed')

def test_loyalty_spend():
    with loyalty_guard.guest(spend=True) as (_, read):
        assert read() == 'spend'
        if os.environ['CONTROL'] in {'failure','stop'}:
            raise AssertionError("after staging")

def test_loyalty_reward():
    with loyalty_guard.guest(reward=True) as (_, read):
        assert read() == 'reward'
"""


def run(root, control):
    suite = root / "tests_e2e/testence"
    suite.mkdir(parents=True)
    (suite / "conftest.py").write_text(SUPPORT, encoding="utf-8")
    (suite / "test_local.py").write_text(ITEMS, encoding="utf-8")
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-p",
        "loyalty_plugin",
        "-p",
        "no:cacheprovider",
        "-q",
        "--junitxml=out.xml",
        "--tb=short",
    ]
    if control == "stop":
        command.append("-x")
    result = subprocess.run(
        command,
        cwd=suite,
        capture_output=True,
        timeout=30,
        check=False,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
            "PYTHONPATH": str(Path(__file__).resolve().parent),
            "S8361_ITEMS": "test_loyalty_spend,test_loyalty_reward",
            "S8364_WORKERS": "1",
            "S8361_MODE": "ahead",
            "S8361_OUT": str(suite),
            "ND058_APP_ROOT": str(root),
            "CONTROL": control,
        },
    )
    assert result.returncode == int(control != "normal"), (control, result.returncode)
    cases = ElementTree.parse(suite / "out.xml").findall(".//testcase")
    names = [e.get("name") for e in cases]
    assert names == ["test_loyalty_spend"] + ([] if control == "stop" else ["test_loyalty_reward"])
    assert (suite / "starts").read_text().splitlines() == ["spend", "reward"]
    for role in ("spend", "reward"):
        assert (suite / (role + "-closed")).exists()
        should_open = control != role and (role, control) not in {
            ("reward", "stop"),
            ("spend", "fixture"),
        }
        assert (suite / (role + "-opened")).exists() == should_open
        if not (role == "reward" and control == "stop"):
            stats = json.loads((suite / (role + ".json")).read_text())
            assert bool(stats.get("done")) == should_open
            assert len(stats["reads_ns"]) == int(should_open)
    for case in cases:
        role = case.get("name").split("_")[-1]
        failed = role == "spend" and control in {"failure", "stop"}
        error = role == control or (role == "spend" and control == "fixture")
        assert (case.find("error") is not None) == error
        assert (case.find("failure") is not None) == failed
        assert case.find("skipped") is None
        if role == control:
            assert "launch failed for " + role in case.find("error").get("message")
    print(control, names, "passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as work:
        for control in ("normal", "spend", "reward", "fixture", "failure", "stop"):
            run(Path(work) / control, control)
