"""Check operation, assertion, diagnostic, timing, wire call count and failure parity."""

import json
import sys
from ast import literal_eval
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter_ns, sleep
from unittest.mock import patch

from playwright._impl._connection import Connection
from playwright.sync_api import Error as PlaywrightError
from read_cost import Checks, Engine, allowed

from testence.assurance import ui_steps
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.evidence import EvidenceWriter, read_serial_ledger
from testence.fingerprints import FingerprintStore

STATUS = Target("css", "p.state")
SAVE = Target("role", "button", name="Save")
OK = '<p class="state" id="ok">Ready</p>'
PAGE = '<!doctype html><meta charset="utf-8">'
CASES = {
    "normal": (OK, "passed"),
    "second": ('<p class="state" id="first">Other</p>' + OK, "passed"),
    "split": ('<p class="state" id="ok"><span>Re</span>ady</p>', "passed"),
    "absent": ("<p>Ready</p>", "failed"),
    "wrong": (OK.replace("Ready", "Ready 2"), "failed"),
    "hidden": (OK.replace("Ready", "<span hidden>Ready</span>"), "failed"),
    "invisible": (OK.replace("<p ", '<p style="opacity:0" '), "failed"),
    "duplicate": (OK + OK.replace('id="ok"', 'id="bad"'), "inconclusive"),
    "duplicate_hidden": (OK + OK.replace('id="ok"', 'id="bad" hidden'), "inconclusive"),
    "shadow": (
        '<main></main><script>document.querySelector("main").attachShadow({mode:"open"}).innerHTML=\''
        + OK
        + "';</script>",
        "passed",
    ),
}


def inventory(path):
    counts = Counter()
    for e in read_serial_ledger(path):
        value = e.get("expected")
        if e["kind"] != "assertion" or not isinstance(value, dict) or "text" not in value:
            continue
        description = value.get("target") or ""
        if (
            not description.startswith("css=")
            or " within=" in description
            or " nth=" in description
            or value.get("unique")
            or not value.get("exact")
        ):
            continue
        css = literal_eval(description[4:])
        if allowed(css):
            counts["row" if ":has(" in css else "direct", e["outcome"]] += 1
    print("inventory", dict(counts), flush=True)


@contextmanager
def wire():
    calls = []
    original = Connection._send_message_to_server

    def send(self, obj, method, *args, **kwargs):
        calls.append(method)
        return original(self, obj, method, *args, **kwargs)

    with patch.object(Connection, "_send_message_to_server", send):
        yield calls


def check(actions, target=STATUS, *, outcome="passed", exact=True, unique=False):
    with wire() as calls:
        start = perf_counter_ns()
        try:
            actions.expect_text(
                target,
                "Ready",
                intent="Status",
                exact=exact,
                unique=unique,
                assertion_id="status",
                claim_id="check",
            )
        except StepFailed as exc:
            if outcome == "inconclusive":
                assert isinstance(exc.cause, PlaywrightError) and "strict mode violation" in str(
                    exc.cause
                )
            elif outcome == "failed":
                assert isinstance(exc.cause, AssertionError) and "did not appear" in str(exc.cause)
            else:
                raise
        else:
            assert outcome == "passed"
        elapsed = (perf_counter_ns() - start) / 1e6
    assert actions.engine.active is None
    return elapsed, calls


def do_controls(engine, writer, store, arm):
    page = engine._require_page()
    receipts = {}
    for mode, (markup, outcome) in CASES.items():
        name = f"{arm}-{mode}"
        page.set_content(PAGE + markup)
        actions = Checks(engine, writer, name, store)
        elapsed, calls = check(actions, outcome=outcome)
        if outcome == "passed":
            fp = store.get(name, "Status")
            assert fp["id"] == ("first" if mode == "second" else "ok")
            assert fp == engine._locate(STATUS).evaluate_all(engine._FIRST_FINGERPRINT)
            receipts[mode] = fp
            if arm:
                assert calls == ["getAttribute"]
        else:
            assert store.get(name, "Status") is None
        print(name, outcome, round(elapsed, 2), dict(Counter(calls)), flush=True)
    for mode in ("substring", "unique", "position", "frame", "field"):
        name = f"{arm}-{mode}"
        actions = Checks(engine, writer, name, store)
        page.set_content(PAGE + OK)
        if mode == "field":
            page.set_content(PAGE + '<textarea id="private">private-fixture</textarea>')
            actions.expect_value(
                Target("css", "textarea"),
                "private-fixture",
                intent="Field",
                assertion_id="field",
                claim_id="check",
            )
            assert store.get(name, "Field")["text"] == ""
            continue
        if mode == "frame":
            page.set_content(PAGE + f"<iframe srcdoc='{OK}'></iframe>")
            with engine.frame(Target("css", "iframe")):
                _, calls = check(actions)
        else:
            target = Target("css", "p.state", nth=0) if mode == "position" else STATUS
            _, calls = check(actions, target, exact=mode != "substring", unique=mode == "unique")
        assert len(calls) >= 2 and store.get(name, "Status")["id"] == "ok"
    # One click triggers a delayed replacement. Check the same target again after mutation.
    page.set_content(
        PAGE
        + """<p class="state" id="old">Waiting</p>
        <button onclick="window.receipt=[receipt[0]+1,event.isTrusted];
        setTimeout(()=>document.querySelector('p').outerHTML=
        '&lt;p id=new class=state&gt;Ready&lt;/p&gt;',75)">Save</button>
        <script>window.receipt=[0,false]</script>"""
    )
    name = f"{arm}-replace"
    actions = Checks(engine, writer, name, store)
    actions.click(SAVE)
    check(actions)
    assert page.evaluate("window.receipt") == [1, True]
    assert store.get(name, "Status")["id"] == "new"
    page.evaluate("document.querySelector('p').id='changed'")
    check(Checks(engine, writer, f"{arm}-change", store))
    assert store.get(f"{arm}-change", "Status")["id"] == "changed"
    page.evaluate("document.querySelector('p').remove()")
    check(Checks(engine, writer, f"{arm}-remove", store), outcome="failed")
    assert store.get(f"{arm}-remove", "Status") is None
    page.set_content(PAGE + OK)
    wait = engine._wait_for_visibility

    def finish_late(*args, **kwargs):
        wait(*args, **kwargs)
        # A successful native response delivered outside the original budget.
        sleep(0.35)

    with patch.object(engine, "_wait_for_visibility", finish_late):
        elapsed, _ = check(Checks(engine, writer, f"{arm}-late", store), outcome="failed")
    assert elapsed >= 350 and store.get(f"{arm}-late", "Status") is None
    row = Target("css", '.row:has(strong:text-is("Item 0")) p')
    item = '<article class="row"><strong>Item 0</strong><p id="entry">Ready</p></article>'
    for mode, body, outcome in (
        ("neighbor", item.replace("Ready", "Waiting") + item.replace("Item 0", "Item 1"), "failed"),
        ("double", item + item.replace("<p ", "<p hidden "), "inconclusive"),
        ("row", item.replace("<p ", "<p hidden ").replace("Ready", "Old") + item, "passed"),
    ):
        page.set_content(PAGE + body)
        case = f"{arm}-{mode}"
        check(Checks(engine, writer, case, store), row, outcome=outcome)
        fp = store.get(case, "Status")
        if outcome == "passed":
            assert (
                fp == engine._locate(row).evaluate_all(engine._FIRST_FINGERPRINT)
                and fp["text"] == "Old"
            )
        else:
            assert fp is None
    return receipts


def compare(engine, writer, store, n):
    page = engine._require_page()
    target = STATUS
    if n:
        markup = "".join(
            f'<article class="row"><strong>Item {i}</strong><p id="r{i}">Ready</p></article>'
            for i in range(n)
        )
        target = Target("css", f'.row:has(strong:text-is("Item {n // 2}")) p')
    else:
        markup = OK
    page.set_content(PAGE + markup)
    expected = engine._locate(target).evaluate_all(engine._FIRST_FINGERPRINT)
    assert expected["id"] == (f"r{n // 2}" if n else "ok")
    times = []
    counts = [Counter(), Counter()]
    for pair in range(-1, 12):
        block = [0, 0]
        for arm in (pair % 2, 1 - pair % 2):
            engine.combined = bool(arm)
            for i in range(6):
                name = f"{arm}-bench-{n}-{pair}-{i}"
                elapsed, calls = check(Checks(engine, writer, name, store), target)
                assert store.get(name, "Status") == expected
                assert calls[-1] == "getAttribute" if arm else len(calls) >= 2
                if pair >= 0:
                    counts[arm].update(calls)
                block[arm] += elapsed
        if pair >= 0:
            times.append(block)
    a, b = zip(*times, strict=True)
    print(
        "rows",
        n,
        "ms",
        round(median(a), 2),
        round(median(b), 2),
        "gain pct",
        round(100 * (1 - sum(b) / sum(a)), 2),
        "wins",
        sum(x > y for x, y in times),
        "wire",
        *[dict(r) for r in counts],
        flush=True,
    )
    return dict(n=n, times=times, counts=counts)


def validate(root, store):
    ledger = (root / "steps/run.jsonl").read_bytes()
    assert b"private-fixture" not in ledger
    assert b"private-fixture" not in (root / "memory.json").read_bytes()
    events = [json.loads(line) for line in ledger.splitlines()]
    cases = {}
    for e in events:
        cases.setdefault(e["test"], []).append(e)
    assert len(cases) == 2 * (len(CASES) + 12 + 3 * 13 * 6)
    for name, group in cases.items():
        arm, mode = name.split("-", 1)
        key = "field" if mode == "field" else "status"
        status = CASES.get(
            mode, (None, "failed" if mode in ("remove", "late", "neighbor") else "passed")
        )[1]
        if mode == "double":
            status = "inconclusive"
        (assertion,) = [e for e in group if e["kind"] == "assertion"]
        assert assertion["oracle_kind"] == "ui"
        assert assertion["assertion_id"] == key and assertion["claim_id"] == "check"
        assert assertion["outcome"] == status
        (step,) = [e for e in group if e["kind"] == "step.end" and e["step"] == assertion["step"]]
        assert step["operation"]["method"] == ("expect_value" if mode == "field" else "expect_text")
        assert step["operation"]["dispatch"] == ("returned" if status == "passed" else "raised")
        assert step["status"] == ("ok" if status == "passed" else "fail")
        if status == "passed":
            assert list(ui_steps(group)) == [key]
            assert step["fingerprint"] == store.get(name, "Field" if mode == "field" else "Status")
            if mode == "field":
                assert step["fingerprint"]["text"] == ""
        else:
            assert not step.get("fingerprint")
    print("validated", len(cases))


def run(root, ledger, engine_class=Engine):
    root.mkdir()
    inventory(ledger)
    engine = engine_class(headed=False, debug_port=0, timeout_ms=320, browser_channel="chromium")
    store = FingerprintStore(root / "memory.json", worker="")
    try:
        engine.start()
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
            refs = []
            for arm in (0, 1):
                engine.combined = bool(arm)
                refs.append(do_controls(engine, w, store, arm))
            assert refs[0] == refs[1]
            engine.timeout_ms = 1500
            samples = [compare(engine, w, store, n) for n in (0, 50, 500)]
        store.flush()
        validate(root, FingerprintStore(root / "memory.json", worker=""))
        (root / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]), Path(sys.argv[2]))
