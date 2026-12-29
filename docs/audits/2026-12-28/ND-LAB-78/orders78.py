"""Run one panel cell on an archived src tree, with optional post-run receipts."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-77"))
import scope77  # noqa: E402

import orders76  # isort: skip  # noqa: E402

DELAYS = ((0, 0), (0, 0), (40, 0), (0, 40), (90, 0), (0, 90), (120, 75), (130, 100))
orders76.DELAYS = DELAYS


def timed_form(bench, mode):
    orders76.folder = folder
    orders76.name = name
    orders76.prepare(bench, mode)
    if size == "large":
        buttons = "".join(f"<button>Dish {i}</button>" for i in range(1000))
        bench.FORM = bench.FORM.replace("<label>", buttons + "<label>").replace(
            'querySelector("button")', 'querySelector("label + button")'
        )
        assert (
            bench.FORM.count("<button>") == 1001
            and 'querySelector("label + button").onclick' in bench.FORM
        )
    if mode == "probe":
        source = (orders76.LAB75 / "pulse.py").read_text(encoding="utf-8")
        recording = source[source.index("def recording(") : source.index("def observe(")]
        bench.START_PROBE += (
            "\n" + recording + "\n" + (HERE / "record.py").read_text(encoding="utf-8")
        )
        bench.FORM = bench.FORM.replace(
            "stamps.changed=performance.now();",
            "stamps.changed=performance.now(); stamps.origin=performance.timeOrigin;",
        )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    name, side, size, mode = sys.argv[2:]
    assert (
        side in ("base", "candidate") and size in ("small", "large") and mode in ("stock", "probe")
    )
    scope77.orders77.prepare = timed_form
    scope77.folder = folder
    scope77.name = name
    scope77.arm = "panel"
    trial = orders76.run.cycle.trial
    trial.prepare = scope77.prepare
    trial.cell(folder, folder.parent / side, name, 32, mode)
