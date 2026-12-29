"""Compare four-worker UI outcome detection, exact fields and linked fresh reads."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import subprocess
import sys
import textwrap
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

import outcome_timeline
from session_scale import (
    ROOT,
    LoadedRun,
    LoopbackHTTPServer,
    evaluate_ci,
    load_aggregate,
    load_run,
    write,
)
from step_scale import Orders, plan

DELAYS = (0, 0, 10, 20, 40, 70, 100, 150, 180, 250, 350, 550)
FAST_FEEDBACK = (0, 37, 8, 77, 20, 53, 12, 100, 26, 63, 17, 43)
FIELDS = {"items": 10, "tax": 2, "total": 12}


def tick():
    return time.monotonic_ns() / 1e6


class InvoiceServer(LoopbackHTTPServer):
    args: argparse.Namespace
    form: str
    revisions: Counter[str]
    controls: bool
    barrier: threading.Barrier
    posts: list[dict[str, int | float]]


class TimedOrders(Orders):
    """Keep control pauses outside the state lock shared by all requests."""

    server: InvoiceServer

    def do_POST(self):
        entered = tick()
        key = self.path.removeprefix("/save/")
        if not key.isdigit():
            return super().do_POST()
        number = int(key)
        i = self.server.revisions[key] + 1
        shared = self.server.controls and number < 3 and i == 2
        if shared:
            self.server.barrier.wait(timeout=4)
        synced = tick()
        if shared or (self.server.controls and number == 0 and i == 3):
            time.sleep(0.7)
        released = tick()
        with self.lock:
            acquired = tick()
            self.handle_order()
            sent = tick()
            self.server.posts.append(
                dict(
                    number=number,
                    revision=i,
                    entered=entered,
                    synced=synced,
                    released=released,
                    acquired=acquired,
                    sending=self.sending,
                    sent=sent,
                )
            )

    def send(self, *args, **kwargs):
        self.sending = tick()
        return super().send(*args, **kwargs)


FORM = """<!doctype html>
<label>Order<input></label><button>Save</button>
<output data-testid="message">Pending</output>
<div data-testid="items"></div><div data-testid="tax"></div><div data-testid="total"></div>
<aside data-testid="rejected" hidden>Rejected</aside>
<span data-testid="failed" hidden>Failed</span>
<script>
document.querySelector("button").onclick = async event => {
    if (!event.isTrusted) return;
    const body = document.querySelector("input").value;
    const r = await fetch("/save/NUMBER", {method:"POST",body});
    if (!r.ok) return;
    const data = await r.json();
    const i = data.revision;
    const fault = i === FAULT_AT ? FAULT_MODE : "healthy";
    const update = () => {
        const message = document.querySelector("output");
        message.dataset.testid = "saved-" + i;
        message.textContent = "Saved revision " + i;
        const fields = document.querySelectorAll("div");
        fields[0].textContent = "items " + (i*10);
        fields[1].textContent = "tax " + (i*2 - (fault === "tax" ? 1 : 0));
        fields[2].textContent = "total " + (i*12);
        if (fault === "conflict") {
            const error = document.querySelector('[data-testid="failed"]');
            error.hidden = false;
            setTimeout(() => error.hidden = true, 235);
        }
    };
    const delay = fault === "conflict" ? 2850 : data.delay;
    if (delay) setTimeout(update, delay); else update();
};
</script>"""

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
    try:
        assert testence_api.get_fresh(state).json=={"order":None}
        ex.goto(f"/form/{number}")
        ex.expect_text(Target("testid","message"),"Pending",exact=True)
        for i in range(1, STEPS+1):
            order=f"order-{number}-v{i}"
            saved=Target("testid",f"saved-{i}")
            outcomes={"ok":saved,"invalid":Target("testid","rejected"),"failed":Target("testid","failed")}
            ex.fill(Target("role","textbox",name="Order"),order)
            with ex.expect_outcome(outcomes,expected="ok",timeout_ms=6500):
                ex.click(Target("role","button",name="Save"))
            ex.expect_text(saved,f"Saved revision {i}",exact=True,
                assertion_id=f"a.visible.{i}",claim_id=f"visible.{i}")
            for key,factor in FIELDS.items():
                ex.expect_text(Target("testid",key),f"{key} {i*factor}",exact=True,
                    assertion_id=f"a.{key}.{i}",claim_id=f"{key}.{i}")
            ex.verify_state("order", lambda:testence_api.get_fresh(state),
                ExpectedState.fields("my revision",{"order":order}),
                assertion_id=f"a.stored.{i}",claim_id=f"stored.{i}")
    finally:
        assert testence_api.delete(state).status==204
        assert testence_api.get_fresh(state).json=={"order":None}
"""

PROFILE = """import json,os,time
from pathlib import Path
from testence.engine.playwright_cdp import PlaywrightCdpEngine
worker = os.environ.get("PYTEST_XDIST_WORKER")
samples = []
if worker:
    original = PlaywrightCdpEngine.element_fingerprint
    def measured(self, target):
        start = time.perf_counter_ns()
        try:
            return original(self,target)
        finally:
            samples.append((time.perf_counter_ns()-start,target.kind))
    PlaywrightCdpEngine.element_fingerprint = measured

def pytest_sessionfinish(session, exitstatus):
    if worker:
        Path("fp-"+worker+".json").write_text(json.dumps(samples))
"""


def invoice_plan(steps):
    spec = plan(steps)
    rules = spec["x-testence-ui"]
    spec["x-testence-persistence"] = {}
    for i in range(1, steps + 1):
        aid = f"a.visible.{i}"
        rules[aid]["target"] = f"testid='saved-{i}'"
        if i > 1:
            rules[aid]["actions_after"] = f"a.visible.{i - 1}"
        spec["x-testence-persistence"][f"a.stored.{i}"] = dict(
            ui=aid, method="POST", write="/save/{number}", read="/state/{number}"
        )
        for field, factor in FIELDS.items():
            cid = f"{field}.{i}"
            spec["claims"].append(
                dict(id=cid, statement=f"Revision {i} updates {field}", oracles=["ui"])
            )
            spec["scenarios"][0]["claims"].append(cid)
            spec["assertions"].append(
                dict(id="a." + cid, claim_id=cid, oracle="ui", expected=f"{field} {factor * i}")
            )
            rules["a." + cid] = {**rules[aid], "target": f"testid='{field}'"}
    return spec


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def validate_variant(number, events, args):
    failed = args.mode != "healthy"
    last = args.at if failed else args.steps
    actions = []
    latencies = []
    errors = []
    fingerprints = []
    read_count = 0
    links = {}
    click_step = None
    checks = []
    oracle = None
    started = None
    for event in events:
        kind = event["kind"]
        op = event.get("operation") or {}
        if kind == "step.start" and op.get("method") == "fill":
            assert started is None
            started = datetime.fromisoformat(event["ts"])
        if kind == "step.end":
            if event["status"] != "ok":
                errors.append((event["step"], event["error"]))
            if op.get("method") in ("fill", "click"):
                assert event["status"] == "ok" and op["dispatch"] == "returned"
                actions.append(op["method"])
                if op["method"] == "click":
                    click_step = event["step"]
            if event.get("fingerprint"):
                fingerprints.append((event["step"], event["fingerprint"]))
        if kind == "note" and event.get("text") == "UI outcome observed":
            actions.append(event["outcome"])
        if kind in ("persistence.write", "api.request"):
            links[event["event_id"]] = event
        if kind == "oracle":
            assert oracle is None
            oracle = event
        if kind == "assertion":
            cid = event["claim_id"]
            assert event["assertion_id"] == "a." + cid and started is not None
            actions.append((cid, event["oracle_kind"], event["outcome"]))
            # UI assertions carry a step. An API assertion links to write/read events.
            step = event["step"] if event["oracle_kind"] == "ui" else None
            checks.append((cid, step, event["expected"], event["outcome"]))
            key, revision = cid.split(".")
            i = int(revision)
            if key != "stored":
                text = f"Saved revision {i}" if key == "visible" else f"{key} {FIELDS[key] * i}"
                assert event["expected"]["exact"] and event["expected"]["text"] == text
                field = f"saved-{i}" if key == "visible" else key
                assert event["expected"]["target"] == f"testid='{field}'"
                continue
            assert oracle and event["persistence"] == oracle["persistence"]
            reference = event["persistence"]
            save = links.pop(reference["write_id"])
            read = links.pop(reference["read_id"])
            assert save["kind"] == "persistence.write" and read["kind"] == "api.request"
            assert save["assertion_ref"] == event["assertion_id"] and save["step"] == click_step
            assert save["method"] == "POST" and read["method"] == "GET"
            assert read["write_id"] == save["event_id"] and read["url"].endswith(f"/state/{number}")
            assert read["status"] == save["status"] == 200
            assert reference["calls"] == oracle["observation"]["attempts"]
            read_count += reference["calls"]
            assert event["expected"]["fields"] == {"order": f"order-{number}-v{i}"}
            if event["outcome"] == "passed":
                assert event["actual"] == event["expected"]["fields"]
                assert oracle["ok"] and reference["calls"] == 1
                latencies.append(
                    round((datetime.fromisoformat(event["ts"]) - started).total_seconds() * 1000, 1)
                )
            else:
                assert not oracle["ok"]
                previous = f"order-{number}-v{i - 1}" if i > 1 else None
                assert event["actual"] == {"order": previous}
            started = None
            click_step = None
            oracle = None
    expected: list[str | tuple[str, str, str]] = []
    for i in range(1, last + 1):
        fault = args.mode if i == last else "healthy"
        expected.extend(("fill", "click"))
        if fault == "conflict":
            break
        expected.append("ok")
        for key in ("visible", *FIELDS):
            bad = fault == "tax" and key == "tax"
            expected.append((f"{key}.{i}", "ui", "failed" if bad else "passed"))
            if bad:
                break
        if fault != "tax":
            expected.append((f"stored.{i}", "api", "failed" if fault == "lost" else "passed"))
    assert actions == expected, (number, actions)
    assert len(latencies) == last - int(failed) and oracle is None
    if args.mode == "conflict":
        assert len(errors) == 1 and "conflicting outcomes visible" in errors[0][1]
    elif args.mode == "tax":
        assert len(errors) == 1 and f"tax {last * 2}" in errors[0][1]
        assert f"showing 'tax {last * 2 - 1}'" in errors[0][1]
    else:
        assert not errors
    assert Orders.reads[str(number)] == read_count + 2
    if not failed:
        assert len(fingerprints) == 1 + 6 * last
    return latencies, fingerprints, checks, [step for step, _ in errors]


def validate(root, run_id, args):
    path = root / "runs" / run_id
    run = LoadedRun.from_events(load_run(path), path)
    timing = load_aggregate(path)
    assert not run.integrity_errors and not timing["issues"]
    assert len(timing["workers"]) == 4 and timing["attempts"] == args.cases
    assert len(run.tests) == len({t.variant_id for t in run.tests}) == args.cases
    assert not any(t.reruns for t in run.tests)
    assurance = Counter(t.assurance for t in run.tests)
    negative = args.mode != "healthy"
    # A conflict fails before a bound assertion. Missing proof must not pass CI.
    status = {"healthy": "verified", "conflict": "inconclusive"}.get(args.mode, "violated")
    assert assurance == {status: args.cases}
    numbers = {hashlib.sha256(str(i).encode()).hexdigest(): i for i in range(args.cases)}
    grouped = defaultdict(list)
    variants: dict[int, str] = {}
    for event in run.events:
        if "number" in event.get("parameters", {}):
            n = numbers[event["parameters"]["number"]]
            assert variants.setdefault(n, event["variant_id"]) == event["variant_id"]
            grouped[n].append(event)
    assert set(grouped) == set(range(args.cases))
    samples = []
    fingerprints = {}
    assertions = {}
    errors: Counter[str] = Counter()
    workers = {}
    for n, events in grouped.items():
        if args.timeline:
            (workers[n],) = {e["worker"] for e in events if e["kind"] == "test.start"}
        durations, fps, checks, failures = validate_variant(n, events, args)
        samples.extend(durations)
        fingerprints[n] = fps
        assertions[n] = checks
        errors.update(failures)
    last = args.at if negative else args.steps
    assert Orders.writes == Counter(
        (str(n), f"order-{n}-v{i}") for n in range(args.cases) for i in range(1, last + 1)
    )
    assert not Orders.orders
    assert Orders.counts["form"] == Orders.counts["delete"] == args.cases
    assert timing["polling"]["api_calls"] == Orders.counts["read"] + Orders.counts["delete"]
    files = list(root.glob("fp-gw*.json"))
    assert len(files) == 4
    costs = defaultdict(list)
    for p in files:
        for ns, kind in json.loads(p.read_text()):
            costs[kind].append(ns)
    count = sum(map(len, costs.values()))
    if not negative:
        assert count == sum(map(len, fingerprints.values()))
    if args.timeline:
        write(root / "posts.json", args.posts)
        report = outcome_timeline.collect(
            root, args.posts, workers, args.steps, args.pattern, args.timeline == "controls"
        )
        write(root / "timeline.json", report)
    return dict(
        variants=digest(variants),
        fingerprints=digest(fingerprints),
        assertions=digest(assertions),
        assurance=dict(assurance),
        failures=dict(errors),
        writes=sum(Orders.writes.values()),
        server=dict(Orders.counts),
        events=dict(Counter(e["kind"] for e in run.events)),
        ops={r["name"]: [r["n"], r["ms"]] for r in timing["operations"]},
        fingerprint_cost={k: [len(v), round(sum(v) / 1e6, 1)] for k, v in costs.items()},
        last_worker_ms=max(w["attempt_ms"] for w in timing["workers"]),
        completed=len(samples),
        p50_ms=median(samples) if samples else None,
        p95_ms=sorted(samples)[math.ceil(0.95 * len(samples)) - 1] if samples else None,
    )


def measure(args, url):
    root = args.out.resolve()
    run_id = "invoice-" + root.name
    spec = invoice_plan(args.steps)
    write(root / "plan.json", spec)
    write(
        root / "testence.json",
        dict(project_id="step-scale", base_url=url, auth="none", api_prefix="/save/"),
    )
    code = (
        args.test.replace("CASES", str(args.cases))
        .replace("STEPS", str(args.steps))
        .replace("CLAIMS", repr(spec["scenarios"][0]["claims"]))
        .replace("FIELDS", repr(FIELDS))
    )
    for name, body in [
        ("test_amend.py", code),
        ("conftest.py", PROFILE),
        ("pytest.ini", "[pytest]\n"),
    ]:
        (root / name).write_text(body, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
    env.update(
        PYTHONPATH=str(args.source.resolve()),
        PYTEST_ADDOPTS="",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_RUNS_ROOT=str(root / "runs"),
        TESTENCE_RUN_ID=run_id,
    )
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
    begin = time.perf_counter()
    receipt = evaluate_ci(
        run_dir=root / "runs" / run_id,
        run_id=run_id,
        test_exit=proc.returncode,
        ui_plan=root / "plan.json",
    )
    ci_ms = round((time.perf_counter() - begin) * 1000, 1)
    write(root / "ci.json", receipt)
    negative = args.mode != "healthy"
    assert receipt["quality"]["mode"] == "assurance"
    assert proc.returncode == int(negative) and receipt["quality"]["exit_code"] == (
        10 if negative else 0
    )
    assert negative or receipt["final_exit"] == 0
    data = validate(root, run_id, args)
    row = dict(
        id=run_id,
        mode=args.mode,
        scope=args.scope,
        cases=args.cases,
        steps=args.steps,
        at=args.at,
        plan=digest(spec),
        test=digest(code),
        **({"timeline": args.timeline} if args.timeline else {}),
        delays=args.pattern,
        seconds=seconds,
        ci_ms=ci_ms,
        pytest=proc.returncode,
        quality=receipt["quality"]["exit_code"],
        **data,
    )
    write(root / "result.json", row)
    print(
        run_id, seconds, row["p95_ms"], row["assurance"], row["failures"], row["fingerprint_cost"]
    )


def scope_invoice(form: str, test: str, scope: str) -> tuple[str, str]:
    """Vary the outcome locators without changing any action or bound assertion."""
    if scope == "page":
        return form, test
    if scope == "css":
        # Vary only the three alternatives. Keep the saved test ID in the
        # following exact assertion and its reviewed plan binding.
        original = 'outcomes={"ok":saved,"invalid":Target("testid","rejected"),"failed":Target("testid","failed")}'
        if test.count(original) != 1:
            raise ValueError("the outcome alternatives changed")
        return form, test.replace(
            original,
            """outcomes={"ok":Target("css",f'[data-testid="saved-{i}"]'),"invalid":Target("css",'[data-testid="rejected"]'),"failed":Target("css",'[data-testid="failed"]')}""",
        )
    if scope == "mixed":
        marker = 'data-testid="failed" hidden'
        locator = 'Target("testid","failed")'
        if form.count(marker) != 1 or test.count(locator) != 1:
            raise ValueError("the failure outcome changed")
        return (
            form.replace(marker, 'data-testid="failed" role="alert" aria-label="Failed" hidden'),
            test.replace(locator, 'Target("role","alert",name="Failed")'),
        )
    if scope != "frame":
        raise ValueError(f"unknown outcome scope: {scope}")
    # Keep navigation and cleanup in the outer document. Include a decoy
    # outside the frame so accidental top-level reads cannot pass unnoticed.
    before, start, body = test.partition('        ex.goto(f"/form/{number}")\n')
    body, end, cleanup = body.partition("    finally:\n")
    if not start or not end:
        raise ValueError("the invoice test boundaries changed")
    # Timeline clocks must come from the document that owns the form.
    body = body.replace("page=ex.engine._require_page()", "page=ex.engine._require_js_scope()")
    return (
        '<!doctype html><iframe width="900" height="500" data-testid="checkout" '
        f'srcdoc="{html.escape(form, quote=True)}"></iframe><p data-testid="failed">Outside</p>',
        before
        + start
        + '        with ex.engine.frame(Target("testid","checkout")):\n'
        + textwrap.indent(body, "    ")
        + end
        + cleanup,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--scope", choices=("page", "mixed", "frame", "css"), default="page")
    parser.add_argument("--cases", type=int, default=12)
    parser.add_argument("--mode", choices=("healthy", "tax", "lost", "conflict"), default="healthy")
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--fast-feedback", action="store_true", help="alternate 0–100 ms UI delays on each page"
    )
    parser.add_argument(
        "--timeline",
        choices=("observe", "controls"),
        help="Profile healthy responses, optionally with known delays (4 cases, >=4 steps)",
    )
    args = parser.parse_args()
    if args.cases < 4 or args.steps < 2 or not __debug__:
        parser.error("need at least four variants, two steps and Python assertions enabled")
    args.at = (args.steps + 1) // 2
    args.pattern = FAST_FEEDBACK if args.fast_feedback else DELAYS
    form, args.test = FORM, TEST
    controls = args.timeline == "controls"
    if args.timeline:
        if args.mode != "healthy":
            parser.error("timeline needs completed healthy writes")
        if controls:
            if args.fast_feedback:
                parser.error("controls require the fixed control delay")
            if args.cases != 4 or args.steps < 4:
                parser.error("timing controls need four cases and at least four steps")
            args.pattern = (550,)
        form, args.test = outcome_timeline.instrument(form, TEST, controls)
        args.posts = []
    # Orders serves isolated per-variant state without login or delayed API visibility.
    args.shared = False
    args.badge = None
    args.save_delays = ()
    args.stale_reads = 0
    args.out.mkdir(parents=True, exist_ok=False)
    with InvoiceServer(("127.0.0.1", 0), TimedOrders if args.timeline else Orders) as server:
        server.args = args
        if args.timeline:
            server.posts = args.posts
            server.controls = controls
            server.barrier = threading.Barrier(3)
        # Substitute the JSON string before escaping the iframe attribute.
        form = form.replace("FAULT_AT", str(args.at)).replace("FAULT_MODE", json.dumps(args.mode))
        server.form, args.test = scope_invoice(form, args.test, args.scope)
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
