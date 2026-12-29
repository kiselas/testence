"""Alternate two independent exact checks and one simultaneous group in Chromium."""

from __future__ import annotations

import json
import sys
from statistics import median
from time import perf_counter_ns
from types import SimpleNamespace

from testence.assurance import ui_steps
from testence.contracts import PlanSpec
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.pytest_plugin import _TestContract

NAMES = {"venue": "Лесное бистро", "dish": "Суп из грибов"}
FIELDS = {k: Target("role", "heading", name=v) for k, v in NAMES.items()}
HTML = "<h1>Лесное бистро</h1><h2>Суп из грибов</h2>"


def plan(group: bool) -> PlanSpec:
    return PlanSpec.from_dict(
        {
            "schema": "testence/planspec/2",
            "id": "headings",
            "project_id": "audit",
            "title": "Open menu",
            "scenarios": [{"id": "one", "title": "Menu", "claims": ["menu"]}],
            "claims": [dict(id="menu", statement="Review both headings", oracles=["ui"])],
            "assertions": [
                dict(id=k, claim_id="menu", oracle="ui", expected=v) for k, v in NAMES.items()
            ],
            "x-testence-ui": {
                k: dict(check="expect_text", target=v.describe(), unique=True)
                | ({"together": "page"} if group else {})
                for k, v in FIELDS.items()
            },
        }
    )


def measure(engine, group: bool, mode: str, budget: int, *, delay: int = 120) -> float:
    p = plan(group)
    context = _TestContract(p, "plan.json", ("menu",), "one", {})
    events = [dict(kind="test.start", **context.ledger_context())]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    ex = Actions(engine, writer, "case", plan=p)
    page = engine.native_page()
    page.set_content(
        {
            "ready": HTML,
            "first": "<h1>Лесное бистро</h1>",
            "second": "<h2>Суп из грибов</h2>",
            "absent": "<main>Missing</main>",
            "delayed": "<main>Loading</main>",
        }[mode]
    )
    if mode == "delayed":
        page.evaluate(
            "([html,ms])=>{setTimeout(()=>document.body.innerHTML=html,ms)}", [HTML, delay]
        )
    start = perf_counter_ns()
    failed = False
    try:
        with ex.soft("Both headings"):
            if group:
                ex.expect_together("page", FIELDS, timeout_ms=budget)
            else:
                for key, target in FIELDS.items():
                    ex.expect_text(
                        target, NAMES[key], unique=True, assertion_id=key, claim_id="menu"
                    )
    except StepFailed:
        failed = True
    elapsed = (perf_counter_ns() - start) / 1e6
    expected = {
        "first": ["passed", "failed"],
        "second": ["failed", "passed"],
        "absent": ["failed", "failed"],
    }.get(mode, ["passed", "passed"])
    outcomes = [e["outcome"] for e in events if e["kind"] == "assertion"]
    if (
        failed != ("failed" in expected)
        or outcomes != expected
        or list(ui_steps(events)) != list(FIELDS)
    ):
        raise RuntimeError("unexpected evidence", mode, group, outcomes, len(ui_steps(events)))
    if failed and elapsed < budget * (1 if group else expected.count("failed")) * 0.99:
        raise RuntimeError("short wait")
    return round(elapsed, 3)


def compare(reverse: bool, budget: int, sweep: bool) -> dict:
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=budget)
    results = {}
    try:
        engine.start()
        for group in (reverse, not reverse):
            measure(engine, group, "ready", budget)
        cases = (
            ("ready", 30),
            ("delayed", 10),
            ("absent", 1 if budget == 10000 else 5),
        )
        if sweep:
            cases = [("first", 3), ("second", 3)] + [
                (n, 6) for n in (25, 70, 120, 175, 240, 400, 600)
            ]
        for mode, count in cases:
            pairs = []
            for i in range(count):
                first = reverse ^ bool(i % 2)
                scenario, delay = ("delayed", mode) if isinstance(mode, int) else (mode, 120)
                pair = {
                    arm: measure(engine, arm, scenario, budget, delay=delay)
                    for arm in (first, not first)
                }
                pairs.append([pair[False], pair[True]])
            medians = [median(p[j] for p in pairs) for j in (0, 1)]
            results[mode] = {
                "pairs": pairs,
                "medians_ms": medians,
                "reduction_pct": round((1 - medians[1] / medians[0]) * 100, 2),
            }
        return results
    finally:
        engine.stop()


if __name__ == "__main__":
    print(json.dumps(compare(bool(int(sys.argv[1])), int(sys.argv[2]), sys.argv[3:] == ["sweep"])))
