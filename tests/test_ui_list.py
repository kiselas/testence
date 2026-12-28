"""Count and read a list entry and its surrounding heading in the same live document."""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from testence.assurance import index_ui_attempt, ui_steps
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.pytest_plugin import _TestContract
from testence.ui_policy import ui_plan_errors

ROW = "section.list article.entry"
FIELDS = {
    "heading": Target("css", "main h1"),
    "count": Target("css", ROW),
    "name": Target("css", ROW + " a"),
    "state": Target("css", ROW + " p"),
    "amount": Target("css", ROW + " strong"),
}
VALUES = {"heading": "Orders", "count": "1", "name": "Dinner", "state": "Ready", "amount": "120"}
ITEM = '<article class="entry"><a>Dinner</a><p>Ready</p><strong>120</strong></article>'
MARKUP = f'<main><h1>Orders</h1><section class="list">{ITEM}</section></main>'


def document():
    return {
        "schema": "testence/planspec/2",
        "id": "orders",
        "project_id": "audit",
        "title": "Orders",
        "scenarios": [{"id": "one", "title": "One order", "claims": ["return"]}],
        "claims": [dict(id="return", statement="Back to order list", oracles=["ui"])],
        "assertions": [
            dict(id=k, claim_id="return", oracle="ui", expected=v) for k, v in VALUES.items()
        ],
        "x-testence-ui": {
            k: dict(
                check="expect_count" if k == "count" else "expect_text",
                target=v.describe(),
                together="listing",
                actions=[dict(method="click", target="testid='back'")],
            )
            for k, v in FIELDS.items()
        },
    }


@pytest.mark.parametrize("bad", ["0", "2", "01", " 1", None, True, 1, 1.0])
def test_one_is_explicit_and_canonical(bad):
    doc = document()
    doc["assertions"][1]["expected"] = bad
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize(
    "fault",
    ["alone", "second", "button", "filter", "hidden", "mixed", "unrelated", "position", "union"],
)
def test_invalid_list_plan(fault):
    doc = document()
    rules = doc["x-testence-ui"]
    if fault == "alone":
        del rules["count"]["together"]
    elif fault == "second":
        rules["heading"]["check"] = "expect_count"
        doc["assertions"][0]["expected"] = "1"
    elif fault == "button":
        rules["amount"]["check"] = "expect_enabled"
        doc["assertions"][-1]["expected"] = "enabled"
    elif fault == "filter":
        rules["count"]["target"] = "css='article:has(a)'"
    elif fault == "hidden":
        rules["count"]["target"] = "css='article:visible'"
    elif fault == "mixed":
        rules["name"]["target"] = Target("css", "a", within=FIELDS["count"]).describe()
    elif fault == "unrelated":
        rules["count"]["target"] = "css='section.other'"
    elif fault == "position":
        rules["name"]["target"] = "css='article:nth-child(2) a'"
    else:
        rules["state"]["target"] = "css='a, p'"
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def observed(browser):
    plan = PlanSpec.from_dict(document())
    ctx = _TestContract(plan, "plan.json", ("return",), "one", {})
    events = [dict(kind="test.start", **ctx.ledger_context())]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    browser.native_page().set_content(MARKUP)
    return Actions(browser, cast(EvidenceWriter, writer), "case", plan=plan), events


@pytest.mark.parametrize(
    ("html", "failed"),
    [
        (MARKUP.replace("Ready", "Spent"), {"state"}),
        (MARKUP.replace("Orders", "Other"), {"heading"}),
        (MARKUP.replace("120", "1200"), {"amount"}),
        (MARKUP.replace("<a>", "<a hidden>"), {"name"}),
        (MARKUP.replace("<strong>120</strong>", "") + "<strong>120</strong>", {"amount"}),
        (MARKUP.replace(ITEM, ""), set(FIELDS) - {"heading"}),
        (
            MARKUP.replace(ITEM, ITEM + ITEM.replace("<article ", "<article hidden ")),
            set(FIELDS) - {"heading"},
        ),
        (
            MARKUP.replace(ITEM, ITEM + '<article class="entry" hidden></article>'),
            set(FIELDS) - {"heading"},
        ),
        (MARKUP.replace("<article ", "<article hidden "), set(FIELDS) - {"heading"}),
        ("<main><h1>Wrong screen</h1></main>", set(FIELDS)),
    ],
)
def test_independent_results_for_one_observation(observed, html, failed):
    ex, events = observed
    ex.engine.native_page().set_content(html)
    with pytest.raises(StepFailed):
        ex.expect_together("listing", FIELDS, timeout_ms=220)
    checks = [e for e in events if e["kind"] == "assertion"]
    assert {e["assertion_id"] for e in checks if e["outcome"] == "failed"} == failed
    assert {e["assertion_id"] for e in checks if e["outcome"] == "passed"} == FIELDS.keys() - failed
    assert list(ui_steps(events)) == list(FIELDS)
    sample = ex.engine.wait_ledger()[-1]
    assert sample["ok"] is True
    expected = "ambiguous" if html.count("<article") > 1 else "mismatch"
    assert sample["condition"] == expected


def test_remount_observes_new_entry(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("<main>Loading</main>")
    page.evaluate("html=>{setTimeout(()=>document.body.innerHTML=html,80)}", MARKUP)
    ex.expect_together("listing", dict(reversed(FIELDS.items())), timeout_ms=1500)
    assert list(ui_steps(events)) == list(FIELDS)
    count = next(e for e in events if e["kind"] == "assertion" and e["assertion_id"] == "count")
    assert count["actual"]["count"] == 1
    assert count["actual"]["visible"] is True
    assert ex.engine.wait_ledger()[-1]["condition"] == "matched"


def test_outgoing_screen_can_contain_multiple_rows(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(MARKUP.replace(ITEM, ITEM + ITEM).replace("Orders", "Editor"))
    page.evaluate("html=>{setTimeout(()=>document.body.innerHTML=html,120)}", MARKUP)
    ex.expect_together("listing", FIELDS, timeout_ms=1500)
    assert list(ui_steps(events)) == list(FIELDS)
    assert all(e["outcome"] == "passed" for e in events if e["kind"] == "assertion")


def test_disjoint_frames_never_add_up(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.evaluate("""() => {
        let n=0
        const update=()=>{
            document.querySelector('h1').textContent=n%2?'Orders':'Elsewhere'
            document.querySelector('p').textContent=n%2?'Pending':'Ready'
            n++
            window.turn=requestAnimationFrame(update)
        }
        update()
    }""")
    try:
        with pytest.raises(StepFailed):
            ex.expect_together("listing", FIELDS, timeout_ms=350)
    finally:
        page.evaluate("cancelAnimationFrame(window.turn)")
    wrong = [
        e["assertion_id"] for e in events if e["kind"] == "assertion" and e["outcome"] == "failed"
    ]
    assert wrong in (["heading"], ["state"])


def test_failed_transport_never_returns_evidence_of_absence(observed, monkeypatch):
    ex, events = observed

    def broken(*args):
        raise ConnectionError

    monkeypatch.setattr(ex.engine, "observe_together", broken)
    with pytest.raises(StepFailed):
        ex.expect_together("listing", FIELDS)
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["inconclusive"] * len(
        FIELDS
    )


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    root = tmp_path_factory.mktemp("list")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (root / "plan.json").write_text(json.dumps(document()))
    (root / "test_orders.py").write_text(
        f"""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["return"])
def test_orders(ex):
    ex.goto("data:text/html,<button data-testid='back' onclick='document.querySelector(\\"main\\").hidden=false'>Back</button>{MARKUP.replace("<main>", "<main hidden>").replace('"', "'")}")
    ex.click(Target("testid","back"))
    ex.expect_together("listing",{{k:Target('css',v) for k,v in { {k: v.value for k, v in FIELDS.items()}!r}.items()}})
""",
        encoding="utf-8",
    )
    result = debug(root, "test_orders.py::test_orders")
    assert result["exit_code"] == 0, result["output_tail"]
    return load_plan(root / "plan.json"), load_run(Path(result["run_dir"]))


def test_review(replay):
    plan, events = replay
    run = LoadedRun.from_events(events)
    assert run.tests[0].assurance == "verified"
    assert not ui_plan_errors(run, plan)
    assert list(ui_steps(events)) == list(FIELDS)
    waits = next(e["by_op"]["observe_together"] for e in events if e["kind"] == "test.waits")
    assert waits["n"] == 1
    assert waits["conditions"] == {"matched": waits["outcomes"]["ok"]}


@pytest.mark.parametrize("reason", ["ambiguous", "mismatch"])
@pytest.mark.parametrize("orphan", ["name", "state", "amount"])
def test_unconfirmed_row_cannot_supply_a_matching_child(replay, reason, orphan):
    _, original = replay
    events = deepcopy(original)
    start = next(e for e in events if e["kind"] == "test.start")
    group = next(
        e
        for e in events
        if e["kind"] == "step.end" and e.get("operation", {}).get("method") == "expect_together"
    )
    group["status"] = "fail"
    checks = {e["assertion_id"]: e for e in events if e["kind"] == "assertion"}
    for aid in ("count", "name", "state", "amount"):
        checks[aid].update(outcome="failed", actual={"error": reason})
    # The independent heading can still pass. Child failures are bound.
    assert list(ui_steps(events)) == list(FIELDS)
    checks[orphan].update(
        outcome="passed",
        actual={"target": FIELDS[orphan].describe(), "matched": True, "unique": True},
    )
    assert ui_steps(events) == {}
    rejected: dict[str, str] = {}
    _, steps = index_ui_attempt(events, start, interrupted={}, rejected=rejected)
    assert not steps
    assert rejected == dict.fromkeys(FIELDS, "matched field without a confirmed unique visible row")


@pytest.mark.parametrize("reason", ["ambiguous", "mismatch"])
def test_inconsistent_adapter_cannot_issue_partial_matches(observed, monkeypatch, reason):
    ex, events = observed
    monkeypatch.setattr(
        ex.engine, "observe_together", lambda *_: [None, reason, None, reason, reason]
    )
    with pytest.raises(StepFailed):
        ex.expect_together("listing", FIELDS)
    checks = [e for e in events if e["kind"] == "assertion"]
    assert len(checks) == len(FIELDS)
    assert all(
        c["outcome"] == "inconclusive" and c["actual"] == {"error": "unavailable"} for c in checks
    )
    assert events[-1]["operation"]["dispatch"] == "raised"
    assert "confirmed unique visible row" in events[-1]["error"]


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "expected",
        "actual",
        "declared",
        "foreign",
        "method",
        "action",
        "context",
        "count-target",
        "api-count",
        "api-inside",
        "api-instead",
    ],
)
def test_false_proof_is_rejected(replay, fault):
    plan, original = replay
    events = deepcopy(original)
    count = next(e for e in events if e["kind"] == "assertion" and e["assertion_id"] == "count")
    if fault == "missing":
        events.remove(count)
    if fault == "api-count":
        count["oracle_kind"] = "api"
    if fault in ("api-inside", "api-instead"):
        event = count
        if fault == "api-instead":
            event = next(e for e in events if e.get("operation", {}).get("method") == "click")
        index = events.index(event)
        write = {
            k: event[k]
            for k in ("test", "case_id", "variant_id", "attempt_id", "proof_id", "worker")
        }
        write.update(kind="api.request", method="POST", status=201, url="/orders")
        if fault == "api-instead":
            assert events[index + 1]["kind"] == "step.end"
            events[index : index + 2] = [write]
        else:
            events.insert(index, write)
        for i, e in enumerate(events, 1):
            e["seq"] = i
    if fault in ("expected", "actual"):
        count[fault]["count"] = True
    if fault in ("declared", "count-target"):
        declared = next(e for e in events if e["kind"] == "test.start")["assertions"]
        spec = next(s for s in declared if s["id"] == "count")
        if fault == "declared":
            spec["expected"] = "2"
        else:
            spec["simultaneous"]["target"] = "css='another'"
    if fault == "foreign":
        count["proof_id"] = "other"
    if fault == "method":
        count["expected"]["check"] = "expect_text"
    if fault in ("action", "context"):
        for e in events:
            if e.get("operation", {}).get("method") == "click":
                if fault == "action":
                    e["target"] = "testid='foreign'"
                else:
                    e["operation"]["browser_context"] = "another"
    assert ui_plan_errors(LoadedRun.from_events(events), plan)


def test_counted_scan_counts_before_filters_and_resets_across_documents(browser, monkeypatch):
    from testence.engine import playwright_wait, row
    from testence.engine.protocol import RowCheck

    page = browser.native_page()
    items = list(FIELDS.items()) + [
        (tag, Target("css", ROW + " " + tag)) for tag in ("b", "i", "em")
    ]
    checks = [
        RowCheck(
            key,
            "return",
            "expect_count" if key == "count" else "expect_text",
            target,
            VALUES.get(key, key),
        )
        for key, target in items
    ]
    children = {t: page.locator(t.value) for _, t in items}
    document = page.locator("html")
    query = row.build_scan(page, document, children, checks)
    with monkeypatch.context() as legacy:
        legacy.setattr(playwright_wait, "_driver_version", "unknown")
        reference = row.build_scan(page, document, children, checks)
    assert "testence_scan=c8" not in str(reference)
    if playwright_wait._driver_version == "1.62.0":
        assert "testence_scan=c8" in str(query)
        assert "testence_scan=d8" not in str(query)
    good = MARKUP.replace("</article>", "<b>b</b><i>i</i><em>em</em></article>")
    flags = "row," + ",".join(f"v{i}" for i in range(8))
    for markup, expected in [
        (good, flags),
        (
            good.replace("<em>", "<em hidden>other</em><em>").replace(
                "</main>", "<h1 hidden>other</h1></main>"
            ),
            "d1,d8," + flags,
        ),
        (good.replace("<em>em</em>", ""), flags[:-3]),
        (good, flags),
    ]:
        page.set_content(markup)
        for scan in (query, reference):
            assert scan.get_attribute("data-scan", timeout=2000) == expected
