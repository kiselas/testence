"""Compare old/new on the same form, retaining the control outside the CSS scope."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-65"))
import orders  # noqa: E402
from analyze import base  # noqa: E402

REVS = {"old": "740727c", "new": orders.trial.ROOT}
PAIRS = 6
FIELD = orders.FIELD + orders.SCOPE


def customize(bench):
    for key in ("before", "after"):
        bench.PLAN["x-testence-ui"][key]["target"] = FIELD
    bench.TEST = bench.TEST.replace(
        'Target("css","input.receipt")',
        'Target("css","input.receipt",within=Target("css","section.panel"))',
    )
    receipt = '<input readonly class="receipt" id="draft" data-testid="receipt" value="draft">'
    assert bench.FORM.count(receipt) == 1
    bench.FORM = bench.FORM.replace(receipt, '<input class="receipt" value="filed">')
    bench.FORM = bench.FORM.replace("</section>", receipt + "</section>")
    bench.TEST = (
        bench.TEST.replace(
            "assert expression in (ex.engine._VISIBLE_VALUE_SAMPLE, ex.engine._VISIBLE_VALUE)",
            """if expression != ex.engine._VISIBLE_VALUE:
            return evaluate(locator, expression, *args, **kwargs)""",
        )
        .replace(
            "    def pause(page, gap):",
            """    page_evaluate = Page.evaluate
    def direct(page, expression, *args, **kwargs):
        if expression != getattr(ex.engine, "_VISIBLE_CSS_VALUE", None):
            return page_evaluate(page, expression, *args, **kwargs)
        start = perf_counter_ns()
        result = page_evaluate(page, expression, *args, **kwargs)
        reads.append((perf_counter_ns() - start) // 1000)
        outcomes.append(result)
        return result

    def pause(page, gap):""",
        )
        .replace(
            'with patch.object(Locator, "evaluate_all", snapshot),',
            'with patch.object(Page,"evaluate",direct), patch.object(Locator, "evaluate_all", snapshot),',
        )
    )


def compare(root, *, script=__file__):
    times = {}
    for i in range(PAIRS):
        for rev in list(REVS)[:: (-1 if i % 2 else 1)]:
            name = f"p{i}-{rev}"
            with (root / f"{name}.log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        script,
                        str(root),
                        rev,
                        name,
                        str(base.CASES),
                        "clean",
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                times[name] = time.perf_counter() - start
            print(name, round(times[name], 3), flush=True)
            (root / "times.json").write_text(json.dumps(times))


def report(root):
    base.FIELD = FIELD
    base.INTENTS[2] = base.INTENTS[5] = f"expect exact visible value at {FIELD}"
    times = base.read(root / "times.json")
    assert len(times) == 2 * PAIRS
    baseline = None
    all_rows = {rev: [] for rev in REVS}
    differences = []
    for i in range(PAIRS):
        pair = []
        for rev in REVS:
            name = f"p{i}-{rev}"
            identity, data = base.cell(root, name, rev, remounted=True, separate=True)
            if baseline is None:
                baseline = identity
            assert baseline == identity
            rows = data.pop("rows")
            for events in base.attempts(root / name / "runs" / ("session-" + name)):
                (sample,) = [e for e in events if "reads_us" in e]
                if rev == "new":
                    assert "hidden" not in sample["states"]
            all_rows[rev].extend(rows)
            pair.append(dict(process=times[name] * 1000, **data, **base.describe(rows)))
        a, b = pair
        delta = {
            k: round(b[k] - a[k], 3)
            for k in ("process", "pytest", "through", "ms", "reads", "read_ms", "pause_ms", "click")
        }
        differences.append(delta)
        print(i, round(a["process"], 2), round(b["process"], 2), delta)
    print("median delta", {k: round(median(d[k] for d in differences), 3) for k in differences[0]})
    for rev, rows in all_rows.items():
        print(rev, base.describe(rows))
    (root / "summary.json").write_text(
        json.dumps(dict(identity=baseline, deltas=differences, rows=all_rows))
    )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        compare(folder)
    elif sys.argv[2] == "report":
        report(folder)
    else:
        rev, name, n, fault = sys.argv[2:]
        orders.run(folder, REVS[rev], name, int(n), False, fault, customize=customize)
