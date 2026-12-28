"""Additional checks separate from the timed cohorts."""

import os
import subprocess
import sys
import time
from pathlib import Path

import series87 as lab

BRIEF = """
@pytest.fixture(autouse=True)
def disappearance(ex, observed_checks):
    yield
    page = ex.engine._require_page()
    page.wait_for_function("() => !!window.lab87.removed", timeout=2000)
    assert page.locator("#both").count() == 0
"""

API = """
@pytest.fixture(autouse=True)
def foreign_write(ex, variant, testence_api, monkeypatch):
    check = ex.expect_visible
    def injected(target, *args, **kwargs):
        if variant == "reference" and kwargs.get("assertion_id") == "a.both":
            assert testence_api.post("/api/state/post").status == 200
        return check(target, *args, **kwargs)

    monkeypatch.setattr(ex, "expect_visible", injected)
"""


def child(out, project, group, index):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    if group == "brief":
        bench.FORM_OBSERVER += BRIEF
        lab.child(out, project, group, index)
    elif group == "api":
        import testence

        assert Path(testence.__file__).resolve().parent.parent == project / "src"
        plan, test = lab.specification(bench)
        original = bench.form_html
        bench.form_html = lambda variant: lab.form(original, "early", index, variant)
        bench.FORM_OBSERVER += API + "\n" + (lab.HERE / "observe87.py").read_text(encoding="utf-8")
        result = bench.run(
            out,
            bench.VALID,
            test=test,
            plan=plan,
            channel=lab.series83.CHANNEL,
            check_integrity=True,
        )
        assert result["pytest"] == 0 and result["quality"] == 10 and result["form_checks"] == 4
    else:
        assert group in ("late", "long")
        bench.FORM_OBSERVER += "\n" + (lab.HERE / "meter87.py").read_text(encoding="utf-8")
        lab.child(out, project, group, index)


def series(root, name, group, count):
    dest = root / name
    dest.mkdir()
    for i in range(count):
        for arm in lab.ARMS[:: 1 if i % 2 == 0 else -1]:
            path = dest / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        __file__,
                        str(path),
                        "child",
                        str(project),
                        group,
                        str(i),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                elapsed = time.perf_counter() - start
            (path / "external.json").write_text(str(elapsed))
            print(name, path.name, round(elapsed, 4), flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]))
    else:
        series(root, mode, sys.argv[3], int(sys.argv[4]))
