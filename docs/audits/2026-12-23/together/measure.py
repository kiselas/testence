"""Exercise bound Actions, rendered checks, fingerprints and the on-disk writer."""

from __future__ import annotations

import argparse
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

ROW = Target("testid", "reward")
BUTTON = Target("css", "button", within=ROW)
FIELDS = {"status": Target("css", ".state", within=ROW), "caption": BUTTON, "available": BUTTON}
VALUES = {"status": "Ready", "caption": "Use", "available": "enabled"}
HTML = """<article data-testid="reward"><span class="state">Ready</span><button>Use</button></article>"""


def contract(joint):
    rules = {}
    for key, target in FIELDS.items():
        check = "expect_enabled" if key == "available" else "expect_text"
        rules[key] = {"check": check, "target": target.describe()}
        if check == "expect_text":
            rules[key]["unique"] = True
        if joint:
            rules[key]["together"] = "offer"
    plan = PlanSpec.from_dict(
        {
            "schema": "testence/planspec/2",
            "id": "rows",
            "project_id": "audit",
            "title": "Rewards",
            "scenarios": [{"id": "one", "title": "One reward", "claims": ["reward"]}],
            "claims": [dict(id="reward", statement="Review one reward", oracles=["ui"])],
            "assertions": [
                dict(id=k, claim_id="reward", oracle="ui", expected=v) for k, v in VALUES.items()
            ],
            "x-testence-ui": rules,
        }
    )
    return _TestContract(plan, "plan.json", ("reward",), "one", {})


def bind(writer, case, engine, ctx, meta):
    writer.bind_test(
        case,
        plan=meta["plan"],
        claims=meta["claims"],
        assertions=meta["assertions"],
        plan_digest=ctx.plan.digest,
        test_digest="sha256:" + "a" * 64,
        policy_digest=POLICY_DIGEST,
    )
    writer.emit("test.start", test=case)
    return Actions(engine, writer, case, plan=ctx.plan)


def trial(ex, joint):
    start = perf_counter_ns()
    if joint:
        ex.expect_together("offer", FIELDS, timeout_ms=1000)
    else:
        for key in ("status", "caption"):
            ex.expect_text(
                FIELDS[key], VALUES[key], unique=True, assertion_id=key, claim_id="reward"
            )
        ex.expect_enabled(BUTTON, assertion_id="available", claim_id="reward")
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
                assert set(ui_steps(events)) == set(FIELDS)
                assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["passed"] * 3
                cases += 1
    return cases


def stats(rows):
    return {"median": median(rows), "p95": sorted(rows)[math.ceil(0.95 * len(rows)) - 1]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--busy", action="store_true")
    parser.add_argument("--pairs", type=int, default=80)
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium", trace="on" if args.trace else "off"
    )
    engine.start()
    try:
        page = engine.native_page()
        page.set_content(HTML)
        if args.busy:
            page.evaluate("""() => {
                window.turns=0
                window.work=setInterval(()=>{
                    const t=performance.now()
                    while(performance.now()-t<6) {}
                    window.turns++
                },30)
            }""")
        plain, group = contract(False), contract(True)
        plans = [(p, p.ledger_context()) for p in (plain, group)]
        rows = [[], []]
        delayed = []
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            writer = EvidenceWriter(path, project_id="audit")
            try:
                for i in range(10 + args.pairs):
                    for j in [1, 0] if i % 2 else [0, 1]:
                        case = f"reward-{i}-{j}"
                        ex = bind(writer, case, engine, *plans[j])
                        elapsed = trial(ex, j)
                        writer.emit("test.end", test=case, status="passed")
                        writer.unbind_test(case)
                        if i >= 10:
                            rows[j].append(elapsed)
                for i in range(5):
                    case = f"remount-{i}"
                    ex = bind(writer, case, engine, *plans[1])
                    page.evaluate("""() => {
                        const row=document.querySelector("article"),fresh=row.cloneNode(true)
                        row.querySelector("button").disabled=true
                        const start=performance.now()
                        setTimeout(()=>{row.replaceWith(fresh);window.ready=performance.now()-start},100)
                    }""")
                    elapsed = trial(ex, True)
                    delayed.append([elapsed, page.evaluate("()=>window.ready")])
                    writer.emit("test.end", test=case, status="passed")
                    writer.unbind_test(case)
            finally:
                writer.close()
            turns = page.evaluate("()=>{clearInterval(window.work);return window.turns || 0}")
            assert not args.busy or turns > 0
            saved = engine.finish_recording(failed=False, directory=path)
            assert bool(saved) == args.trace
            cases = verify(writer.path)
            assert cases == 2 * (10 + args.pairs) + 5
            print(
                json.dumps(
                    {
                        "trace": args.trace,
                        "busy": args.busy,
                        "turns": turns,
                        "verified_bindings": cases,
                        "separate": rows[0],
                        "together": rows[1],
                        "delayed": delayed,
                    }
                )
            )
            print("separate", stats(rows[0]), "together", stats(rows[1]))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
