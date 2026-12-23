"""Alternate two orders, write each property and check all IDs on disk."""

from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.assurance import POLICY_DIGEST, ui_steps
from testence.contracts import PlanSpec
from testence.dsl.steps import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.pytest_plugin import _TestContract

ROW = "section.list article.order"
SELECTORS = {
    "heading": "main h1",
    "count": ROW,
    "title": ROW + " a",
    "state": ROW + " p",
    "total": ROW + " strong",
}
FIELDS = {key: Target("css", value) for key, value in SELECTORS.items()}
VALUES = {"heading": "Orders", "count": "1", "title": "Dinner", "state": "Ready", "total": "120"}
PAGE = """<main><h1>Orders</h1><section class="list"><article class="order">
<div><a>Dinner</a><p>Ready</p></div><strong>120</strong></article></section></main>"""
PAIRS = 60
WARMUP = 8


def contract(joint):
    rules = {}
    for key, target in FIELDS.items():
        if not joint and key == "count":
            continue
        rules[key] = {
            "check": "expect_count" if key == "count" else "expect_text",
            "target": target.describe(),
        }
        if joint:
            rules[key]["together"] = "list"
    plan = PlanSpec.from_dict(
        {
            "schema": "testence/planspec/2",
            "id": "orders",
            "project_id": "audit",
            "title": "Orders",
            "scenarios": [{"id": "one", "title": "Review", "claims": ["entry"]}],
            "claims": [dict(id="entry", statement="Review one order", oracles=["ui"])],
            "assertions": [
                dict(id=key, claim_id="entry", oracle="ui", expected=VALUES[key]) for key in rules
            ],
            "x-testence-ui": rules,
        }
    )
    ctx = _TestContract(plan, "plan.json", ("entry",), "one", {})
    return plan, ctx.ledger_context()


def measure(ex, joint):
    start = perf_counter_ns()
    if joint:
        ex.expect_together("list", FIELDS, timeout_ms=10000)
    else:
        for key, target in FIELDS.items():
            if key == "count":
                ex.expect_count(target, 1)
            else:
                ex.expect_text(target, VALUES[key], assertion_id=key, claim_id="entry")
    return (perf_counter_ns() - start) / 1e6


def verify(path):
    events = []
    cases = 0
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if event["kind"] == "test.start":
                events = []
            events.append(event)
            if event["kind"] == "test.end":
                joint = event["test"].endswith("-1")
                keys = list(FIELDS) if joint else [k for k in FIELDS if k != "count"]
                assert list(ui_steps(events)) == keys
                checks = [e for e in events if e["kind"] == "assertion"]
                assert [e["assertion_id"] for e in checks] == keys
                assert all(e["outcome"] == "passed" for e in checks)
                if not joint:
                    assert sum(e["kind"] == "step.end" and e["status"] == "ok" for e in events) == 5
                cases += 1
    assert cases == 2 * (WARMUP + PAIRS)
    return cases


def main():
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium", timeout_ms=10000
    )
    plans = [contract(False), contract(True)]
    times = [[], []]
    engine.start()
    try:
        engine.native_page().set_content(PAGE)
        with tempfile.TemporaryDirectory() as output:
            writer = EvidenceWriter(Path(output), project_id="audit")
            try:
                for i in range(PAIRS + WARMUP):
                    for j in [1, 0] if i % 2 else [0, 1]:
                        plan, meta = plans[j]
                        case = f"entry-{i}-{j}"
                        writer.bind_test(
                            case,
                            plan=meta["plan"],
                            claims=meta["claims"],
                            assertions=meta["assertions"],
                            plan_digest=plan.digest,
                            test_digest="sha256:" + "a" * 64,
                            policy_digest=POLICY_DIGEST,
                        )
                        writer.emit("test.start", test=case)
                        elapsed = measure(Actions(engine, writer, case, plan=plan), j)
                        writer.emit("test.end", test=case, status="passed")
                        writer.unbind_test(case)
                        if i >= WARMUP:
                            times[j].append(elapsed)
            finally:
                writer.close()
            cases = verify(next(Path(output).rglob("run.jsonl")))
    finally:
        engine.stop()
    print(
        json.dumps(
            {
                "cases": cases,
                "ms": times,
                "median": [median(t) for t in times],
                "p95": [sorted(t)[math.ceil(0.95 * len(t)) - 1] for t in times],
            }
        )
    )


if __name__ == "__main__":
    main()
