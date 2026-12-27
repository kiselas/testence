"""One new pytest project per measurement. Pin both the runner and the evaluator."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REVS = ("c9379a5", "0cac060")
DELAYS = (0, 40, 60, 85)
CHANNEL = "chromium-headless-shell"
CASES = 32
PAIRS = 5

# Instrument only the final bound expect_value. Do not retain the field value.
OBSERVE = """
from contextlib import contextmanager
from time import perf_counter_ns
from unittest.mock import patch
from playwright.sync_api import Locator, Page

@contextmanager
def observe(ex):
    reads, pauses, outcomes, gaps = [], [], [], []
    evaluate, wait = Locator.evaluate_all, Page.wait_for_timeout

    def snapshot(locator, expression, *args, **kwargs):
        assert expression in (ex.engine._VISIBLE_VALUE_SAMPLE, ex.engine._VISIBLE_VALUE)
        start = perf_counter_ns()
        result = evaluate(locator, expression, *args, **kwargs)
        reads.append((perf_counter_ns() - start) // 1000)
        status = result[0] if isinstance(result, list) else result
        assert status in ("matched", "different", "hidden", "missing", "ambiguous")
        outcomes.append(status)
        return result

    def pause(page, gap):
        start = perf_counter_ns()
        result = wait(page, gap)
        pauses.append((perf_counter_ns() - start) // 1000)
        gaps.append(round(gap * 1000))
        return result

    try:
        with patch.object(Locator, "evaluate_all", snapshot), patch.object(Page,"wait_for_timeout",pause):
            yield
    finally:
        ex.note("Field diagnostic",reads_us=reads, pauses_us=pauses, states=outcomes, gaps_us=gaps)
"""


def prepare(bench, fault):
    doc = bench.PLAN
    doc["scenarios"][0]["claims"].append("field")
    doc["claims"].append(dict(id="field", statement="Receipt changes after Save", oracles=["ui"]))
    for label, value in (("before", "draft"), ("after", "filed")):
        doc["assertions"].append(dict(id=label, claim_id="field", oracle="ui", expected=value))
        doc["x-testence-ui"][label] = dict(check="expect_value", target="testid='receipt'")
    doc["x-testence-ui"]["after"].update(
        transition_from="before", actions=doc["x-testence-ui"]["a.visible"]["actions"]
    )
    bench.TEST = (
        bench.TEST.replace('claims=["visible","stored"]', 'claims=["visible","stored","field"]')
        .replace(
            "        ex.fill(",
            """        field=Target("testid","receipt")
        ex.expect_value(field,"draft",assertion_id="before",claim_id="field")
        ex.fill(""",
        )
        .replace(
            '        ex.expect_text(message,"Saved",',
            """        with observe(ex):
            ex.expect_value(field,"filed",assertion_id="after",claim_id="field")
        ex.expect_text(message,"Saved",""",
        )
        + OBSERVE
    )
    action = {
        "clean": 'receipt.value="filed"',
        "hidden": 'receipt.hidden=true; receipt.value="filed"',
        "replacement": """const other=receipt.cloneNode();
            other.hidden=true;
            other.value="filed";
            receipt.replaceWith(other);""",
        "getter": 'Object.defineProperty(receipt,"value",{get:()=>"filed"})',
        "duplicate": """receipt.value="filed";
            receipt.after(receipt.cloneNode());""",
    }[fault]
    change = f"""if(response.ok) {{
        document.querySelector("output").textContent="Saved";
        const receipt=document.querySelector('[data-testid="receipt"]');
        const delay={list(DELAYS)}[Number(value.slice(6))%{len(DELAYS)}];
        const change=()=>{{{action}}};
        if(delay) setTimeout(change, delay);
        else change();
    }}"""
    bench.FORM = bench.FORM.replace(
        "<script>", '<input readonly data-testid="receipt" value="draft"><script>'
    ).replace('if(response.ok) document.querySelector("output").textContent="Saved";', change)
    assert change in bench.FORM and "if(!event.isTrusted) return;" in bench.FORM


def cell(root, rev, name, cases, fault):
    src = root / rev / "src"
    sys.path[:0] = [str(src), str(ROOT)]
    import testence

    assert Path(testence.__file__).resolve().parent.parent == src
    from bench import session_scale

    for fn in (session_scale.evaluate_ci, session_scale.load_aggregate):
        assert Path(fn.__code__.co_filename).resolve().is_relative_to(src)
    prepare(session_scale, fault)
    sys.argv = [
        "session_scale",
        "--source",
        str(src),
        "--cases",
        str(cases),
        "--channel",
        CHANNEL,
        "--check-integrity",
        "--out",
        str(root / name),
    ]
    try:
        session_scale.main()
    finally:
        print("requests", json.dumps(session_scale.TargetApp.counts))


def pairs(root):
    times = {}
    for pair in range(PAIRS):
        for rev in REVS[:: (-1 if pair % 2 else 1)]:
            name = f"p{pair}-{rev}"
            with (root / f"{name}.log").open("x") as log:
                started = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(root), rev, name, str(CASES), "clean"],
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                times[name] = time.perf_counter() - started
            print(name, round(times[name], 3), flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        pairs(folder)
    else:
        assert sys.argv[2] in REVS
        cell(folder, sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
