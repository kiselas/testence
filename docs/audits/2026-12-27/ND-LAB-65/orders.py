"""Paired, serial measurements in pinned source snapshots of the neighbouring branch."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-63"))
import trial  # noqa: E402

REVS = ("5709ea6", "0827520")
PAIRS = 4
SCOPE = " within=(css='section.panel')"
FIELD = "css='input.receipt'"


def run(root, rev, name, n, clocks, fault, *, customize=None):
    original = trial.prepare

    def prepare(bench, fault):
        original(bench, fault)
        target = 'Target("css","section.panel")'
        for action in bench.PLAN["x-testence-ui"]["a.visible"]["actions"]:
            action["target"] += SCOPE
        for key in ("before", "after"):
            bench.PLAN["x-testence-ui"][key]["target"] = FIELD
        bench.TEST = bench.TEST.replace(
            'Target("testid","receipt")', 'Target("css","input.receipt")'
        )
        for label in ("Order", "Save"):
            assert bench.TEST.count(f'name="{label}")') == 1
            bench.TEST = bench.TEST.replace(f'name="{label}")', f'name="{label}",within={target})')
        bench.FORM = (
            bench.FORM.replace("<label>", '<section class="panel"><label>')
            .replace(
                "<button>Save</button>",
                '<button id="original">Save</button></section><label>Order<input></label><button>Save</button>',
            )
            .replace(
                'data-testid="receipt" value="draft"',
                'class="receipt" id="draft" data-testid="receipt" value="draft"',
            )
        )
        bench.FORM = bench.FORM.replace(
            "if(!event.isTrusted) return;",
            """
            if(!event.isTrusted) return;
            const button=event.target.cloneNode(true);
            button.id="replaced";
            event.target.replaceWith(button);
        """,
        )
        if fault == "clean":
            assert bench.FORM.count('receipt.value="filed"') == 1
            bench.FORM = bench.FORM.replace(
                'receipt.value="filed"',
                """
                const next=receipt.cloneNode();
                next.id="filed";
                next.value="filed";
                receipt.replaceWith(next);
            """,
            )
        assert "event.target.replaceWith(button)" in bench.FORM
        if customize is not None:
            customize(bench)
        if clocks:
            bench.START_PROBE += "\n" + (HERE / "probe.py").read_text(encoding="utf-8")
        measure = bench.measure

        def measured(args, *rest):
            args.offset_ms = 0
            return measure(args, *rest)

        bench.measure = measured

    trial.prepare = prepare
    trial.cell(root, rev, name, n, fault)


def series(root):
    times = {}
    for i in range(PAIRS):
        for mode in ("plain", "clock")[:: -1 if i % 2 else 1]:
            reverse = (i % 2) ^ (mode == "clock")
            for rev in REVS[:: -1 if reverse else 1]:
                name = f"{mode}{i}-{rev}"
                with (root / f"{name}.log").open("x") as log:
                    start = time.perf_counter()
                    subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            __file__,
                            str(root),
                            rev,
                            name,
                            str(trial.CASES),
                            mode,
                            "clean",
                        ],
                        check=True,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=240,
                    )
                    times[name] = time.perf_counter() - start
                print(name, round(times[name], 3), flush=True)
                (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        rev, name, cases, mode, fault = sys.argv[2:]
        assert rev in REVS and mode in ("plain", "clock")
        run(folder, rev, name, int(cases), mode == "clock", fault)
