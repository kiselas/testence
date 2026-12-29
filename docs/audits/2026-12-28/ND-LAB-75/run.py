"""Time the first read, an optional independent repeat and the post-click read."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB44 = HERE.parents[1] / "2026-12-27/ND-LAB-44"
sys.path.insert(0, str(HERE.parent / "ND-LAB-71"))
import cycle  # noqa: E402


def prepare(bench, fault):
    cycle.prepare(bench, "clean")
    if fault == "large":
        buttons = "".join(f"<button>Dish {i}</button>" for i in range(1000))
        bench.FORM = bench.FORM.replace("<label>", buttons + "<label>").replace(
            'querySelector("button")', 'querySelector("label + button")'
        )
        assert bench.FORM.count("<button>") == 1001
        assert 'querySelector("label + button").onclick' in bench.FORM
    if fault == "repeat":
        # A separate observer control. Each measurement follows a successful DSL
        # assertion. Never substitute either of these results for a bound step.
        anchor = '        ex.expect_text(message,"Pending")'
        assert bench.TEST.count(anchor) == 1
        bench.TEST = bench.TEST.replace(
            anchor,
            anchor
            + """
        ex.engine.expect_text(message,"Pending")
        assert ex.engine.element_fingerprint(message)["text"] == "Pending" """.rstrip(),
        )
    if fault in ("probe", "repeat"):
        os.environ["LAB44_DIR"] = str(folder / name)
        os.environ["LAB44_METER"] = (LAB44 / "meter.cjs").as_posix()
        bench.START_PROBE += "\n" + (LAB44 / "probe.py").read_text(encoding="utf-8")
        bench.START_PROBE += "\n" + (HERE / "observe.py").read_text(encoding="utf-8")
        main = bench.main

        def measured():
            sys.argv.extend(["--offset-ms", "0"])
            main()

        bench.main = measured


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    rev, name, size, mode = sys.argv[2:]
    assert mode in ("stock", "probe", "repeat", "large")
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    cycle.trial.prepare = prepare
    cycle.trial.cell(folder, rev, name, int(size), mode)
