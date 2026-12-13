"""Exercise an intentional fixed pause, the suggested view wait and two wrong-result controls."""

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from bench import react_latency  # noqa: E402
from testence.metrics import load_run  # noqa: E402
from testence.profiling import summarize  # noqa: E402

CASE = """import pytest
import time
from testence.engine import Target
from bench.react_view_latency import SEARCH, VIEW, ORACLE

@pytest.fixture(autouse=True)
def prepare(ex, request):
    defect='D-44' if request.node.callspec.params['trial']==8 else ''
    ex.goto(f'/?defects={defect}&run=pf-{time.time_ns()}')
    ex.expect_count(Target('css','tbody tr[data-key]'),10)
    ex.engine.eval_js('''() => {
        window.inputCount = 0;
        document.querySelector('input[type=search]').addEventListener('input', () => window.inputCount++);
    }''')
    ex.fill(SEARCH,'mber')

def verify(ex):
    assert ex.engine.eval_js('() => window.inputCount') == 1
    assert ex.engine.eval_js(ORACLE), 'wrong names, count or placeholders'

@pytest.mark.parametrize('trial', range(9))
def test_fixed(ex, trial):
    with ex.step('sync'):
        time.sleep(0.8)
    verify(ex)

@pytest.mark.parametrize('trial', range(9))
def test_view(ex, trial):
    ex.wait_for_view(VIEW,timeout_ms=1500,intent='sync')
    verify(ex)
"""
ORDER = """def pytest_collection_modifyitems(items):
    def order(item):
        i=item.callspec.params['trial']
        return i, (i+int(item.originalname=='test_view'))%2
    items.sort(key=order)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sut", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    (root / "test_search.py").write_text(CASE, encoding="utf-8")
    (root / "conftest.py").write_text(ORDER, encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    react_latency.SUT = args.sut.resolve()
    server = react_latency.start_target(args.port)
    if server is None:
        raise RuntimeError("expected private target server")
    try:
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)]),
            "TESTENCE_RUN_ID": "r-profile-search",
            "TESTENCE_RUNS_ROOT": str(root / "runs"),
            "TESTENCE_AUTH": "none",
            "TESTENCE_BASE_URL": f"http://127.0.0.1:{args.port}",
        }
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--testence-headless",
            "--testence-browser-reuse",
            "test_search.py",
        ]
        proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, timeout=180)
        (root / "pytest.log").write_bytes(proc.stdout + proc.stderr)
        events = load_run(root / "runs" / "r-profile-search")
        profile = summarize(events, limit=200)
        results = {e["test"]: e["status"] for e in events if e["kind"] == "test.end"}
        starts = {
            (e["test"], e["step"])
            for e in events
            if e["kind"] == "step.start" and e["intent"] == "sync"
        }
        measured = [s for s in profile["slow_steps"] if (s["test"], s["step"]) in starts]
        controls = [
            e
            for e in events
            if e["kind"] == "test.phase" and e.get("phase") == "call" and e["status"] == "failed"
        ]
        if (
            len(results) != 18
            or len(measured) != 18
            or proc.returncode != 1
            or len(controls) != 2
            or not all(
                v == ("failed" if k.endswith("[8]") else "passed") for k, v in results.items()
            )
        ):
            raise AssertionError(results)
        if not all(
            (
                "wrong names, count or placeholders"
                if "test_fixed" in e["test"]
                else "view conditions did not hold together"
            )
            in e.get("error", "")
            for e in controls
        ):
            raise AssertionError("incorrect negative-control reason")
        if (
            profile["unpaired_or_invalid"]
            or profile["source_candidates"] != 1
            or profile["wait_sites"][0]["literal_ms"] != 800
        ):
            raise AssertionError("incomplete or misattributed timings")
        samples = {
            arm: [
                s["self_ms"]
                for s in measured
                if arm in s["test"] and results[s["test"]] == "passed"
            ]
            for arm in ("fixed", "view")
        }
        summary = {
            "p50_ms": {k: statistics.median(v) for k, v in samples.items()},
            "samples_ms": samples,
            "controls": [e["test"] for e in controls],
            "site": profile["wait_sites"][0],
            "ok": True,
        }
        (root / "result.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(summary)
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


if __name__ == "__main__":
    main()
