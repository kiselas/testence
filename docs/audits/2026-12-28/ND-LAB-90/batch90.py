"""One browser per worker, one page in a fresh context per independent Save."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import series90

lab = series90.lab
ORDERS = tuple(f"order{i:02}" for i in range(16))


def form(original, case):
    # All orders have the same size, delay and close the dialog the same way.
    with (
        patch.object(lab, "CASES", (case,)),
        patch.object(lab, "condition", lambda *args: (60, "")),
    ):
        return lab.page(original, "save", 0, case)


def child(out, project, kind):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parents[1] == project / "src"
    original = bench.form_html
    # lab.page reads the index in lab.CASES. Never share patch state between HTTP threads.
    pages = {name: form(original, name) for name in ORDERS}
    bench.form_html = pages.__getitem__
    if kind == "driver":
        series90.observe(out, bench)
        bench.FORM_OBSERVER += "\n" + (lab.HERE / "watch89.py").read_text(encoding="utf-8")
    result = bench.run(
        out,
        list(ORDERS),
        test=lab.test_source(bench),
        channel=lab.series83.CHANNEL,
        check_integrity=True,
    )
    assert result["pytest"] == result["quality"] == 0 and result["attempts"] == result[
        "form_checks"
    ] == len(ORDERS)
    assert result["writes"] == result["reads"] == dict.fromkeys(ORDERS, 1)
    assert result["results"] == dict.fromkeys(ORDERS, "verified")


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not any(
        os.environ.get(key)
        for key in ("ALLURE_TESTPLAN_PATH", "PYTEST_PLUGINS", "LAB77_CONTROL", "LAB44_NODE")
    )
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[6])
    else:
        lab.__file__ = __file__
        lab.series(root, mode, "save", int(sys.argv[3]), "overhead")
