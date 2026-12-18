"""Measure repeated changes in an isolated browser. Verify every revision and write."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

from session_scale import (
    ROOT,
    LoadedRun,
    LoopbackHTTPServer,
    TargetApp,
    evaluate_ci,
    load_aggregate,
    load_run,
    write,
)
from step_readiness import Save, summarize_saves, validate_saves

BUTTON_STATES = ("enabled", "disabled")
RECEIPT_FAILURES = ("hidden", "stuck", "vanish")
FAILURES = ("stale", "lost", *RECEIPT_FAILURES)


def plan(steps, badge=None):
    claims = []
    assertions = []
    rules = {}
    for i in range(1, steps + 1):
        if badge:
            cid = f"receipt.{i}"
            aid = "a." + cid
            state = badge if badge in BUTTON_STATES else "visible"
            claims.append(dict(id=cid, statement=f"Receipt {i} is {state}", oracles=["ui"]))
            assertions.append(dict(id=aid, claim_id=cid, oracle="ui"))
            rules[aid] = dict(
                check=f"expect_{state}",
                target=f"text='Receipt {i}'" if badge == "text" else f"testid='revision-{i}'",
                actions=[
                    dict(method="fill", target="role='textbox' name='Order'"),
                    dict(method="click", target="role='button' name='Save'"),
                ],
            )
        for kind, oracle in (("visible", "ui"), ("stored", "api")):
            cid = f"{kind}.{i}"
            aid = "a." + cid
            claims.append(dict(id=cid, statement=f"Revision {i} is {kind}", oracles=[oracle]))
            assertion = dict(id=aid, claim_id=cid, oracle=oracle)
            if oracle == "ui":
                assertion["expected"] = f"Saved revision {i}"
                rules[aid] = dict(
                    check="expect_text",
                    target="testid='message'",
                    actions=[
                        dict(method="fill", target="role='textbox' name='Order'"),
                        dict(method="click", target="role='button' name='Save'"),
                    ],
                )
            assertions.append(assertion)
    return {
        "schema": "testence/planspec/2",
        "id": "step.scale",
        "project_id": "step-scale",
        "title": "Amend an order",
        "scenarios": [dict(id="amend", title="Amend an order", claims=[c["id"] for c in claims])],
        "claims": claims,
        "assertions": assertions,
        "x-testence-ui": rules,
    }


TEST = """import os
from pathlib import Path
import pytest
import testence
from testence.engine import Target
from testence.oracle import ExpectedState

assert Path(testence.__file__).resolve().parent.parent == Path(os.environ["PYTHONPATH"])

@pytest.mark.parametrize("number", range(CASES))
@pytest.mark.testence(plan="plan.json",case_id="amend",claims=CLAIMS)
def test_amend(ex, testence_api, number):
    state=f"/state/{number}"
    message=Target("testid","message")
    try:
        assert testence_api.get_fresh(state).json=={"order":None}
        ex.goto(f"/form/{number}")
        ex.expect_text(message,"Pending")
        for i in range(1, STEPS+1):
            order=f"order-{number}-v{i}"
            ex.fill(Target("role","textbox",name="Order"),order)
            ex.click(Target("role","button",name="Save"))
BADGE_CHECK            ex.expect_text(message,f"Saved revision {i}",
                assertion_id=f"a.visible.{i}",claim_id=f"visible.{i}")
CHECKPOINT            ex.verify_state("order", lambda:testence_api.get_fresh(state),
                ExpectedState.fields("my revision",{"order":order}),
                assertion_id=f"a.stored.{i}",claim_id=f"stored.{i}")
CHECKPOINT    finally:
        assert testence_api.delete(state).status==204
        assert testence_api.get_fresh(state).json=={"order":None}
"""

FORM = """<!DOCTYPE html><label>Order<input></label>
<button>Save</button><output data-testid="message">Pending</output>
BADGE_MARKUP<script>document.querySelector("button").onclick=async()=>{
    const body=document.querySelector("input").value;
    const r=await fetch("/save/NUMBER",{method:"POST",body});
    if(!r.ok) return;
    const data=await r.json();
    UPDATE
    if(data.delay) setTimeout(update,data.delay); else update();
}</script>"""


def form(args):
    if args.revision_check:
        change = (
            'document.body.appendChild(document.createElement("section")).textContent="Saved "+data.revision;'
            if args.revision_check == "count"
            else 'history.replaceState(null,"","#rev-"+data.revision+"-saved");'
        )
        return FORM.replace("BADGE_MARKUP", "").replace(
            "UPDATE",
            """const update=()=>{
                CHANGE
                if(!data.stale) document.querySelector("output").textContent="Saved revision "+data.revision;
            };""".replace("CHANGE", change),
        )
    if args.field:
        if args.field == "value":
            markup = '<input data-testid="receipt" readonly>'
            update = (
                """document.querySelector('[data-testid="receipt"]').value=String(data.revision);"""
            )
        else:
            markup = "".join(
                f'<input data-testid="receipt-{i}" type="checkbox" disabled'
                + (" checked" if i % 2 == 0 else "")
                + ">"
                for i in range(1, args.steps + 1)
            )
            update = """document.querySelector('[data-testid="receipt-'+data.revision+'"]').checked=data.revision%2===1;"""
        return FORM.replace("BADGE_MARKUP", markup).replace(
            "UPDATE",
            """const update=()=>{
                UPDATE_FIELD
                if(!data.stale) document.querySelector("output").textContent="Saved revision "+data.revision;
            };""".replace("UPDATE_FIELD", update),
        )
    if args.attribute:
        return FORM.replace("BADGE_MARKUP", "").replace(
            "UPDATE",
            """const update=()=>{
                const message=document.querySelector("output");
                message.setAttribute("data-revision",String(data.revision));
                if(!data.stale) message.textContent="Saved revision "+data.revision;
            };""",
        )
    if args.pending:
        markup = "".join(
            f'<span data-testid="pending-{i}">Pending {i}</span>' for i in range(1, args.steps + 1)
        )
        return FORM.replace("BADGE_MARKUP", markup).replace(
            "UPDATE",
            """const update=()=>{
                document.querySelector('[data-testid="pending-'+data.revision+'"]').hidden=true;
                if(!data.stale) document.querySelector("output").textContent="Saved revision "+data.revision;
            };""",
        )
    if not args.badge:
        return FORM.replace("BADGE_MARKUP", "").replace(
            "UPDATE",
            'if(data.stale) return;\n    const update=()=>document.querySelector("output").textContent="Saved revision "+data.revision;',
        )
    if args.badge in BUTTON_STATES:
        initial = " disabled" if args.badge == "enabled" else ""
        markup = "".join(
            f'<button data-testid="revision-{i}"{initial}>Receipt {i}</button>'
            for i in range(1, args.steps + 1)
        )
        reveal = """const button=document.querySelector('[data-testid="revision-'+data.revision+'"]');
            if(data.vanish) button.hidden=true;
            button.disabled=DISABLED;""".replace("DISABLED", json.dumps(args.badge == "disabled"))
    elif args.badge == "show":
        markup = "".join(
            f'<span data-testid="revision-{i}" hidden>Receipt {i}</span>'
            for i in range(1, args.steps + 1)
        )
        reveal = (
            """document.querySelector('[data-testid="revision-'+data.revision+'"]').hidden=false;"""
        )
    else:
        markup = '<span id="receipt">Waiting</span>'
        reveal = """document.querySelector("#receipt").textContent="Receipt "+data.revision;"""
    return FORM.replace("BADGE_MARKUP", markup).replace(
        "UPDATE",
        """const update=()=>{
        if(!data.hidden){REVEAL}
        if(!data.stale) document.querySelector("output").textContent="Saved revision "+data.revision;
    };""".replace("REVEAL", reveal),
    )


DELAYS = (0, 0, 20, 50, 80, 120, 180, 250, 350, 500, 700, 1100)
SHORT_DELAYS = tuple(range(0, 151, 10))


class Orders(TargetApp):
    reads = Counter()
    stale = {}
    saves = {}

    def handle_order(self):
        args = self.server.args
        if self.path == "/login" and args.shared and self.command == "POST":
            self.rfile.read(int(self.headers["Content-Length"]))
            self.counts["login"] += 1
            self.send(200, "{}", cookie="synthetic-shared-session")
            return
        parts = self.path.split("/")
        if len(parts) != 3 or not parts[2].isdigit():
            self.send(404)
            return
        if args.shared and self.headers.get("Cookie") != "session=synthetic-shared-session":
            self.send(401)
            return
        _, path, key = parts
        if path == "form" and self.command == "GET":
            self.counts["form"] += 1
            self.send(200, self.server.form.replace("NUMBER", key), "text/html")
        elif path == "save" and self.command == "POST":
            value = self.rfile.read(int(self.headers["Content-Length"])).decode()
            self.writes[key, value] += 1
            self.server.revisions[key] += 1
            i = self.server.revisions[key]
            fault = args.mode if i == args.at else "healthy"
            pattern = args.pattern
            delay = pattern[(i - 1 + int(key)) % len(pattern)] if pattern else args.delay
            if args.save_delays:
                lag = args.save_delays[(i - 1 + int(key)) % len(args.save_delays)]
                self.saves[key, i] = Save(lag, self.orders.get(key), fault == "lost")
            if fault != "lost":
                if args.stale_reads:
                    self.stale[key] = (args.stale_reads, self.orders.get(key))
                self.orders[key] = value
            self.send(
                200,
                json.dumps(
                    dict(
                        revision=i,
                        stale=fault == "stale",
                        **({"hidden": fault in ("hidden", "stuck")} if args.badge else {}),
                        **({"vanish": fault == "vanish"} if args.badge in BUTTON_STATES else {}),
                        delay=1400 if fault == "late" else delay,
                    )
                ),
            )
        elif path == "state" and self.command == "GET":
            self.counts["read"] += 1
            self.reads[key] += 1
            order = self.orders.get(key)
            if args.save_delays and key in self.server.revisions:
                order = self.saves[key, self.server.revisions[key]].read(order)
            if key in self.stale:
                remaining, order = self.stale.pop(key)
                if remaining > 1:
                    self.stale[key] = (remaining - 1, order)
            self.send(200, json.dumps(dict(order=order)))
        elif path == "state" and self.command == "DELETE":
            self.counts["delete"] += 1
            self.orders.pop(key, None)
            self.stale.pop(key, None)
            self.server.revisions.pop(key, None)
            self.send(204)
        else:
            self.send(405)

    def serve_order(self):
        with self.lock:
            self.handle_order()

    do_GET = do_POST = do_DELETE = serve_order


def validate(run, args):
    negative = args.mode in FAILURES
    last = args.at if negative else args.steps
    assert len(run.tests) == len({t.variant_id for t in run.tests}) == args.cases
    assert not run.integrity_errors
    assert all(
        t.assurance == ("violated" if negative else "verified") and not t.reruns for t in run.tests
    )
    actions = defaultdict(list)
    observed = defaultdict(list)
    numbers = {hashlib.sha256(str(i).encode()).hexdigest(): i for i in range(args.cases)}
    inventory = {}
    revision_calls = Counter()
    markers = {}
    for e in run.events:
        if args.revision_check and e["kind"] == "test.waits":
            number = numbers[e["parameters"]["number"]]
            revision_calls[number] += e["by_op"]["expect_" + args.revision_check]["n"]
        if e["kind"] == "oracle" and "observation" in e:
            attempts = e["observation"]["attempts"]
            if e["ok"] and not args.save_delays:
                assert attempts == args.stale_reads + 1
            if args.persistence == "linked":
                assert e["persistence"]["calls"] == attempts
            observed[numbers[e["parameters"]["number"]]].append(attempts)
        if (
            args.field
            and e["kind"] == "step.start"
            and (e.get("target") or "").startswith("testid='receipt")
        ):
            markers[e["variant_id"], e["step"]] = e["intent"]
            continue
        if (
            args.revision_check
            and e["kind"] == "step.start"
            and e["intent"].startswith("check revision ")
        ):
            if args.revision_check == "count":
                assert e["target"] == "css='section'"
            markers[e["variant_id"], e["step"]] = e["intent"]
            continue
        if args.attribute and e["kind"] == "step.start" and "[data-revision]" in e["intent"]:
            assert e["target"] == "testid='message'"
            markers[e["variant_id"], e["step"]] = e["intent"]
            continue
        if (
            args.pending
            and e["kind"] == "step.start"
            and (e.get("target") or "").startswith("testid='pending-")
        ):
            markers[e["variant_id"], e["step"]] = e["intent"]
            continue
        if e["kind"] not in ("step.end", "assertion"):
            continue
        number = numbers[e["parameters"]["number"]]
        assert inventory.setdefault(number, e["variant_id"]) == e["variant_id"]
        if e["kind"] == "step.end":
            op = e.get("operation") or {}
            marker = markers.pop((e["variant_id"], e["step"]), None)
            if marker:
                assert e["status"] == "ok"
                actions[number].append(marker)
            if op.get("method") in ("fill", "click"):
                assert op["dispatch"] == "returned" and e["status"] == "ok"
                actions[number].append(op["method"])
        else:
            cid = e["claim_id"]
            assert e["assertion_id"] == "a." + cid
            actions[number].append((cid, e["oracle_kind"], e["outcome"]))
            if e["outcome"] == "passed" and e["oracle_kind"] == "api":
                assert (
                    e["actual"]
                    == e["expected"]["fields"]
                    == {"order": f"order-{number}-v{cid.split('.')[-1]}"}
                )
    assert not markers
    expected = []
    for i in range(1, last + 1):
        stale = i == last and args.mode == "stale"
        lost = i == last and args.mode == "lost"
        if args.pending:
            marker = f"expect testid='pending-{i}'"
            expected.extend((marker + " visible", "fill", "click", marker + " gone"))
        else:
            expected.extend(("fill", "click"))
        if args.revision_check:
            expected.append(f"check revision {args.revision_check} {i}")
        if args.attribute:
            expected.append(f"expect testid='message' [data-revision] == '{i}'")
        if args.field == "value":
            expected.append(f"expect testid='receipt' to hold '{i}'")
        if args.field == "checkbox":
            state = "checked" if i % 2 else "unchecked"
            expected.append(f"expect testid='receipt-{i}' {state}")
        if args.badge:
            missing = i == last and args.mode in RECEIPT_FAILURES
            expected.append((f"receipt.{i}", "ui", "failed" if missing else "passed"))
            if missing:
                continue
        expected.append((f"visible.{i}", "ui", "failed" if stale else "passed"))
        if not stale:
            expected.append((f"stored.{i}", "api", "failed" if lost else "passed"))
    for number in range(args.cases):
        if args.revision_check:
            assert revision_calls[number] == last
        assert actions[number] == expected, (number, actions[number])
        # Two boundary reads, plus one GET per attempt in this specific oracle.
        assert Orders.reads[str(number)] == 2 + sum(observed[number])
    assert Orders.writes == Counter(
        (str(n), f"order-{n}-v{i}") for n in range(args.cases) for i in range(1, last + 1)
    )
    assert not Orders.orders and not Orders.stale
    assert Orders.counts["login"] == args.cases * int(args.shared)
    assert Orders.counts["delete"] == Orders.counts["form"] == args.cases
    readiness = None
    if args.save_delays:
        samples = validate_saves(args, Orders.saves, observed, last)
        assert len(samples) == args.cases * (last - int(negative))
        assert Orders.counts["read"] == 2 * args.cases + sum(
            len(s.reads) for s in Orders.saves.values()
        )
        write(args.out / "readiness.json", samples)
        readiness = summarize_saves(samples)
    else:
        successful = last - int(negative)
        reads = args.cases * (2 + successful * (1 + args.stale_reads))
        if args.mode == "lost":
            assert Orders.counts["read"] >= reads + args.cases
        else:
            assert Orders.counts["read"] == reads
    return hashlib.sha256(json.dumps(sorted(inventory.items())).encode()).hexdigest(), readiness


def measure(args, url):
    root = args.out.resolve()
    run_id = "steps-" + root.name
    spec = plan(args.steps, args.badge)
    if args.pin_actions:
        for i in range(2, args.steps + 1):
            spec["x-testence-ui"][f"a.visible.{i}"]["actions_after"] = f"a.visible.{i - 1}"
            if args.badge:
                spec["x-testence-ui"][f"a.receipt.{i}"]["actions_after"] = f"a.visible.{i - 1}"
    if args.persistence == "linked":
        spec["x-testence-persistence"] = {
            f"a.stored.{i}": dict(
                ui=f"a.visible.{i}", method="POST", write="/save/{number}", read="/state/{number}"
            )
            for i in range(1, args.steps + 1)
        }
    write(root / "plan.json", spec)
    write(
        root / "testence.json",
        dict(
            project_id="step-scale",
            base_url=url,
            auth="api-session" if args.shared else "none",
            api_login_path="/login",
            **({"api_prefix": "/save/"} if args.persistence else {}),
        ),
    )
    test = (
        TEST.replace("CASES", str(args.cases))
        .replace("STEPS", str(args.steps))
        .replace("CLAIMS", repr(spec["scenarios"][0]["claims"]))
    )
    check = ""
    if args.revision_check == "count":
        check = '            ex.expect_count(Target("css","section"),i,intent=f"check revision count {i}")\n'
    if args.revision_check == "url":
        check = '            ex.expect_url(contains=f"#rev-{i}-saved",intent=f"check revision url {i}")\n'
    if args.attribute:
        check = '            ex.expect_attribute(message,"data-revision",str(i))\n'
    if args.field == "value":
        check = '            ex.expect_value(Target("testid","receipt"),str(i))\n'
    if args.field == "checkbox":
        check = '            ex.expect_checked(Target("testid",f"receipt-{i}"),checked=i%2==1)\n'
    if args.pending:
        test = test.replace(
            "            ex.fill(",
            '            pending=Target("testid",f"pending-{i}")\n'
            "            ex.expect_visible(pending)\n"
            "            ex.fill(",
        )
        check = "            ex.expect_hidden(pending)\n"
    if args.badge:
        target = (
            'Target("testid",f"revision-{i}")'
            if args.badge != "text"
            else 'Target("text",f"Receipt {i}",exact=True)'
        )
        method = spec["x-testence-ui"]["a.receipt.1"]["check"]
        check = (
            f"            ex.{method}({target},\n"
            '                assertion_id=f"a.receipt.{i}",claim_id=f"receipt.{i}")\n'
        )
    test = test.replace("BADGE_CHECK", check)
    if args.channel:
        test = test.replace(
            "    state=",
            '    assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]\n'
            "    state=",
        )
    if args.save_delays:
        test = (
            "import json, time\n"
            + test.replace("    try:", "    marks=[]\n    try:").replace(
                "CHECKPOINT", "            marks.append(time.monotonic_ns())\n"
            )
            + '        Path(f"marks-{number}.json").write_text(json.dumps(marks),encoding="utf-8")\n'
        )
    else:
        test = test.replace("CHECKPOINT", "")
    (root / "test_amend.py").write_text(test, encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
    env.update(
        PYTHONPATH=str(args.source.resolve()),
        PYTEST_ADDOPTS="",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_RUNS_ROOT=str(root / "runs"),
        TESTENCE_RUN_ID=run_id,
    )
    if args.shared:
        env.update(TESTENCE_USER="synthetic@example.test", TESTENCE_PASSWORD="synthetic-only")
    if args.channel:
        env["TESTENCE_BROWSER_CHANNEL"] = args.channel
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "test_amend.py",
        "-n",
        "4",
        "--testence-headless",
        "--testence-browser-reuse",
    ]
    start = time.perf_counter()
    with (root / "pytest.log").open("w") as log:
        proc = subprocess.run(
            cmd, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1800
        )
    seconds = round(time.perf_counter() - start, 3)
    path = root / "runs" / run_id
    ci_started = time.perf_counter()
    receipt = evaluate_ci(
        run_dir=path, run_id=run_id, test_exit=proc.returncode, ui_plan=root / "plan.json"
    )
    ci_ms = round((time.perf_counter() - ci_started) * 1000, 1)
    write(root / "ci.json", receipt)
    negative = args.mode in FAILURES
    assert proc.returncode == int(negative) and receipt["quality"]["exit_code"] == (
        10 if negative else 0
    )
    assert negative or receipt["final_exit"] == 0
    run = LoadedRun.from_events(load_run(path), path)
    digest, readiness = validate(run, args)
    timing = load_aggregate(path)
    counts = {op["name"]: op["n"] for op in timing["operations"]}
    if args.revision_check:
        assert counts["expect_" + args.revision_check] == sum(Orders.writes.values())
    if args.attribute:
        assert counts["expect_attribute"] == sum(Orders.writes.values())
    if args.field == "value":
        assert counts["expect_value"] == sum(Orders.writes.values())
    if args.field == "checkbox":
        last = args.at if negative else args.steps
        assert counts["expect_checked"] == args.cases * ((last + 1) // 2)
        assert counts.get("expect_unchecked", 0) == args.cases * (last // 2)
    if args.pending:
        assert counts["expect_hidden"] == counts["expect_visible"] == sum(Orders.writes.values())
    assert not timing["issues"] and len(timing["workers"]) == 4 and timing["attempts"] == args.cases
    assert timing["polling"]["api_calls"] == Orders.counts["read"] + Orders.counts["delete"]
    assert all(
        b"synthetic-shared-session" not in file.read_bytes() for file in path.glob("run*.jsonl")
    )
    row = dict(
        id=run_id,
        **({"channel": args.channel} if args.channel else {}),
        steps=args.steps,
        stale_reads=args.stale_reads,
        **({"save_delays_ms": args.save_delays, "readiness": readiness} if readiness else {}),
        cases=args.cases,
        delay=args.pattern or args.delay,
        shared=args.shared,
        mode=args.mode,
        badge=args.badge,
        pending=args.pending,
        attribute=args.attribute,
        revision_check=args.revision_check,
        field=args.field,
        at=args.at,
        seconds=seconds,
        pytest=proc.returncode,
        quality=receipt["quality"]["exit_code"],
        ci_ms=ci_ms,
        persistence=args.persistence,
        ledger_bytes=sum(p.stat().st_size for p in path.glob("run*.jsonl")),
        event_counts=dict(Counter(e["kind"] for e in run.events)),
        common_plan_sha256=hashlib.sha256(
            json.dumps({k: v for k, v in spec.items() if k != "x-testence-persistence"}).encode()
        ).hexdigest(),
        variants=digest,
        plan_sha256=hashlib.sha256(json.dumps(spec).encode()).hexdigest(),
        test_sha256=hashlib.sha256(test.encode()).hexdigest(),
        counts=dict(Orders.counts),
        writes=sum(Orders.writes.values()),
        timing=timing,
    )
    write(root / "result.json", row)
    print(run_id, seconds, timing["operations"][:3], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=5)
    persistence_delays = parser.add_mutually_exclusive_group()
    persistence_delays.add_argument(
        "--stale-reads",
        type=int,
        default=0,
        help="return the previous order for this many GETs after each successful save",
    )
    persistence_delays.add_argument(
        "--save-delay", type=int, help="ms from POST to read visibility"
    )
    persistence_delays.add_argument(
        "--mixed-save", action="store_true", help="cycle save visibility from 0 to 1100 ms"
    )
    parser.add_argument("--cases", type=int, default=12)
    parser.add_argument("--channel", choices=("chromium", "chromium-headless-shell"))
    delays = parser.add_mutually_exclusive_group()
    delays.add_argument("--delay", type=int, default=0)
    delays.add_argument("--mixed", action="store_true")
    delays.add_argument("--short", action="store_true", help="cycle delays from 0 to 150 ms")
    parser.add_argument("--shared", action="store_true")
    parser.add_argument(
        "--persistence",
        choices=("control", "linked"),
        help="capture browser writes in both arms, require linked fresh reads in linked",
    )
    parser.add_argument(
        "--pin-actions", action="store_true", help="require a new fill and click for each revision"
    )
    indicators = parser.add_mutually_exclusive_group()
    indicators.add_argument(
        "--revision-check",
        choices=("count", "url"),
        help="check the section count or URL change before the visible confirmation",
    )
    indicators.add_argument(
        "--field",
        choices=("value", "checkbox"),
        help="check the updated field before the visible confirmation",
    )
    indicators.add_argument(
        "--attribute",
        action="store_true",
        help="check the new revision attribute before its visible text",
    )
    indicators.add_argument("--pending", action="store_true", help="check pending marker removal")
    indicators.add_argument(
        "--badge", choices=("show", "text", *BUTTON_STATES), help="also check a revision receipt"
    )
    parser.add_argument("--mode", choices=("healthy", "late", *FAILURES), default="healthy")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    args = parser.parse_args()
    args.pattern = SHORT_DELAYS if args.short else DELAYS if args.mixed else ()
    args.save_delays = DELAYS if args.mixed_save else ()
    if args.save_delay is not None:
        if args.save_delay < 0:
            parser.error("--save-delay must be nonnegative")
        args.save_delays = (args.save_delay,)
    if args.stale_reads < 0:
        parser.error("--stale-reads must be nonnegative")
    if args.mode == "hidden" and args.badge not in ("show", "text"):
        parser.error("hidden requires --badge show or text")
    if args.mode in ("stuck", "vanish") and args.badge not in BUTTON_STATES:
        parser.error("stuck and vanish require --badge enabled or disabled")
    if args.steps < 1 or args.cases < 4 or args.delay < 0:
        parser.error("need at least four cases, one step and a nonnegative delay")
    args.at = (args.steps + 1) // 2
    args.out.mkdir(parents=True, exist_ok=False)
    with LoopbackHTTPServer(("127.0.0.1", 0), Orders) as server:
        server.args = args
        server.form = form(args)
        server.revisions = Counter()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            measure(args, f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
