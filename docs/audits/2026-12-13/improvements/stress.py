"""One corpus item per independent local server. Run at repository root."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

HERE = Path("bench/corpus").resolve()
sys.path.insert(0, str(HERE))
import run as runner  # noqa: E402


def main():
    key, port, target, out = sys.argv[1:]
    runner.SUT = Path(target).resolve()
    root = Path(out).resolve()
    root.mkdir(exist_ok=False)
    item = next(i for i in runner.ITEMS if i.id == key)
    flag = item.defects[0]
    assert flag in {"D-40", "D-44", "C-08-restyle", "C-08-wrap", "C-08-reorder", "C-10", "C-13"}
    claim = "paging" if flag == "D-40" else "substring"
    run_id = "stress-" + flag.lower()
    os.environ.update(
        TESTENCE_BASE_URL=f"http://127.0.0.1:{port}",
        TESTENCE_HEADED="false",
        TESTENCE_AUTH="none",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_RUN_ID=run_id,
        TESTENCE_RUNS_ROOT=str(root),
        TESTENCE_SUT_DEFECTS=flag,
    )
    server = runner.start_target(int(port))
    if server is None:
        raise RuntimeError("port in use")
    start = time.perf_counter()
    try:
        from conftest import Sut

        class Repeat:
            def pytest_generate_tests(self, metafunc):
                cases = [
                    Sut(os.environ["TESTENCE_BASE_URL"], f"{run_id}-{i}", flag) for i in range(100)
                ]
                metafunc.parametrize("sut", cases, ids=[str(i) for i in range(100)])

        os.chdir(HERE)
        rc = pytest.main(
            [
                f"spec_collection.py::{runner.CLAIMS[claim]}",
                "--testence-headless",
                "--testence-browser-reuse",
                "-q",
                "--tb=short",
                "-c",
                "pytest.ini",
                "-p",
                "no:cacheprovider",
            ],
            plugins=[Repeat()],
        )
    finally:
        server.terminate()
        server.wait(timeout=10)
    events = list(runner.load_run(root / run_id))
    failures = []
    tests = [e for e in events if e["kind"] == "test.end"]
    for end in tests:
        group = [e for e in events if e.get("test") == end["test"]]
        expected = "failed" if item.expect_failure else "passed"
        phases = [(e["phase"], e["status"]) for e in group if e["kind"] == "test.phase"]
        ok = end["status"] == expected and phases == [
            ("setup", "passed"),
            ("call", expected),
            ("teardown", "passed"),
        ]
        if item.expect_failure:
            intent, prefix = runner.FAILURE_SIGNALS[flag]
            steps = {
                e["step"] for e in group if e["kind"] == "step.start" and e["intent"] == intent
            }
            ok = ok and any(
                e["kind"] == "step.end"
                and e["step"] in steps
                and e["status"] == "fail"
                and e.get("error", "").startswith(prefix)
                for e in group
            )
        if not ok:
            failures.append(end["test"])
    valid = (
        rc == int(item.expect_failure)
        and len(tests) == len({e["test"] for e in tests}) == 100
        and not failures
        and sum(e["kind"] == "run.end" for e in events) == 1
    )
    result = dict(
        item=key,
        run_id=run_id,
        n=len(tests),
        pytest_exit=int(rc),
        unexpected=failures,
        seconds=round(time.perf_counter() - start, 2),
        valid=valid,
    )
    (root / "result.json").write_text(json.dumps(result, indent=2))
    print(result)
    return int(not valid)


if __name__ == "__main__":
    sys.exit(main())
