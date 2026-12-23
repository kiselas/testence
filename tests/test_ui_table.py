"""An enrollment count alone cannot show which employee got the new program."""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.assurance import ui_steps
from testence.contracts import DocumentError, PlanSpec, load_plan, validate_document
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch

TABLE = Target("css", "section table")
PERSON = "Private synthetic name"
OLD = [PERSON, "Done", "1 / 1"]
ACTIVE = [PERSON, "Learning", "1 / 3"]
NEW = [PERSON, "New", "0 / 1"]


def document():
    rule = dict(check="expect_table", target=TABLE.describe(), columns=[1, 2, 4])
    return {
        "schema": "testence/planspec/2",
        "project_id": "audit",
        "id": "enrollment",
        "title": "Enrollment",
        "claims": [dict(id="launch", statement="Add exactly one enrollment", oracles=["ui"])],
        "scenarios": [dict(id="one", title="One employee", claims=["launch"])],
        "assertions": [dict(id=aid, claim_id="launch", oracle="ui") for aid in ("before", "after")],
        "x-testence-ui": {
            "before": dict(rule, rows=[OLD.copy(), ACTIVE.copy()]),
            "after": dict(
                rule,
                rows=[OLD.copy(), ACTIVE.copy(), NEW.copy()],
                actions_after="before",
                context_from="before",
                actions=[dict(method="click", target="css='button'")],
            ),
        },
    }


@pytest.mark.parametrize(
    "change",
    [
        {"columns": []},
        {"columns": [1, 1, 4]},
        {"columns": [True, 2, 4]},
        {"columns": [0, 2, 4]},
        {"columns": [1, 2, 4.0]},
        {"rows": []},
        {"rows": [OLD, ["partial"]]},
        {"rows": [["a", None, "b"]]},
        {"rows": [["a", " ", "b"]]},
        {"rows": [["a", " padded ", "b"]]},
        {"target": "css='table:visible'"},
        {"target": "css='table:has(tr.active)'"},
        {"target": "css='table' nth=0"},
        {"target": "css='main,table'"},
        {"check": "expect_visible"},
        {"together": "t"},
        {"unique": True},
    ],
)
def test_invalid_table_plan(change):
    doc = document()
    doc["x-testence-ui"]["after"].update(change)
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


def test_no_free_text_override_or_invented_table():
    doc = document()
    doc["assertions"][1]["expected"] = "count only"
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)
    for plan, target, key, claim in (
        (None, TABLE, "after", "launch"),
        (PlanSpec.from_dict(document()), Target("css", "section table", nth=0), "after", "launch"),
        (PlanSpec.from_dict(document()), TABLE, "other", "launch"),
        (PlanSpec.from_dict(document()), TABLE, "after", "other"),
    ):
        ex = Actions(None, None, "case", plan=plan)
        with pytest.raises(ValueError):
            ex.expect_table(target, assertion_id=key, claim_id=claim)


def row(person, status, progress):
    return (
        f"<tr><td>{person}</td><td><span>{status}</span></td><td>date</td><td>{progress}</td></tr>"
    )


def markup(*items):
    return (
        "<section><table><thead><tr><th>Title</th></tr></thead><tbody>"
        + "".join(items)
        + "</tbody><tfoot><tr><td>End</td></tr></tfoot></table></section>"
    )


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize(
    ("html", "reason"),
    [
        (markup(row(*OLD), row(*ACTIVE)), "missing=1"),
        (markup(row(*ACTIVE), row(*NEW), row(*NEW)), "duplicates=1"),
        (markup(row(*OLD), row(*ACTIVE), row(*NEW), row(*NEW)), "duplicates=1"),
        (markup(row(*OLD), row(*ACTIVE), row("Wrong employee", *NEW[1:])), "unexpected=1"),
        (markup(row(*OLD), row(*ACTIVE), row(PERSON, "New", "1 / 1")), "unexpected=1"),
        (markup(row(*OLD), row(*ACTIVE), row(*NEW).replace("<tr>", "<tr hidden>")), "hidden"),
        (
            markup(row(*OLD), row(*ACTIVE), row(*NEW), "<tr hidden><td>duplicate</td></tr>"),
            "hidden",
        ),
        (
            markup(
                row(*OLD), row(*ACTIVE), row(*NEW).replace("<span>", '<span style="opacity:0">')
            ),
            "hidden",
        ),
        (
            markup(row(*OLD), row(*ACTIVE), row(*NEW).replace("<td>date", "<td colspan=2>date")),
            "span",
        ),
        (markup(row(*OLD), row(*ACTIVE), row(*NEW).replace("<td>date</td>", "")), "column"),
        (
            markup(row(*OLD), row(*ACTIVE), row(*NEW))
            + "<section><table hidden></table></section>",
            "multiple",
        ),
    ],
)
def test_real_rows_do_not_accept_wrong_state_or_disclose_values(browser, html, reason):
    browser.native_page().set_content(html)
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    ex = Actions(browser, writer, "case", plan=PlanSpec.from_dict(document()))
    with pytest.raises(StepFailed) as exc:
        ex.expect_table(TABLE, assertion_id="after", claim_id="launch", timeout_ms=350)
    assert reason in str(exc.value.__cause__)
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["failed"]
    assert ui_steps(events) == {}  # No test.start inventory in this isolated DSL call.
    private = json.dumps([events, browser.wait_ledger()])
    assert PERSON not in private and "Wrong employee" not in private


def test_single_sample_accepts_reordering_and_planned_repeats(browser, monkeypatch):
    from playwright.sync_api import Locator

    calls = []
    original = Locator.get_attribute

    def observe(self, name, **kwargs):
        calls.append(name)
        return original(self, name, **kwargs)

    monkeypatch.setattr(Locator, "get_attribute", observe)
    browser.native_page().set_content(markup(row(*ACTIVE), row(*NEW), row(*OLD), row(*NEW)))

    def forbid(_target):
        pytest.fail("the diagnostic must use the same observation")

    monkeypatch.setattr(browser, "element_fingerprint", forbid)
    doc = document()
    doc["x-testence-ui"]["after"]["rows"].append(NEW.copy())
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    ex = Actions(browser, writer, "case", plan=PlanSpec.from_dict(doc))
    ex.expect_table(TABLE, assertion_id="after", claim_id="launch", timeout_ms=1500)
    assert events[-1]["fingerprint"]["text"] == ""
    assert events[-1]["fingerprint"]["tag"] == "table"
    assert PERSON not in json.dumps(events)
    assert calls == ["data-table"]


def test_table_is_fresh_and_ignores_page_world_overrides(browser):
    page = browser.native_page()
    page.set_content(markup(row(*OLD), row(*ACTIVE)))
    browser.expect_table(TABLE, [1, 2, 4], [OLD, ACTIVE], 1500)
    page.evaluate(
        """html=>{
            Object.defineProperty(document.querySelector('td'), 'innerText', {value:'incorrect'});
            setTimeout(()=>document.querySelector("tbody").insertAdjacentHTML("beforeend",html), 90);
        }""",
        row(*NEW),
    )
    browser.expect_table(TABLE, [1, 2, 4], [OLD, ACTIVE, NEW], 1500)
    page.locator("tbody tr").last.evaluate("node=>node.remove()")
    with pytest.raises(AssertionError, match="missing=1"):
        browser.expect_table(TABLE, [1, 2, 4], [OLD, ACTIVE, NEW], 350)


def test_one_correct_row_per_frame_never_proves_two_rows(browser):
    page = browser.native_page()
    page.set_content(markup(row(*OLD), row(*ACTIVE)))
    page.evaluate("""() => {
        let swap = false;
        const change = () => {
            const rows = document.querySelectorAll('tbody tr');
            rows[0].cells[3].textContent = swap ? '1 / 1' : '0 / 1';
            rows[1].cells[3].textContent = swap ? '2 / 3' : '1 / 3';
            swap = !swap;
            window.nextTableFrame = requestAnimationFrame(change);
        };
        change();
    }""")
    try:
        with pytest.raises(AssertionError, match="missing=1 unexpected=1"):
            browser.expect_table(TABLE, [1, 2, 4], [OLD, ACTIVE], 350)
    finally:
        page.evaluate("cancelAnimationFrame(window.nextTableFrame)")


@pytest.mark.parametrize("kind", ["disconnect", "late", "malformed"])
def test_missing_browser_sample_is_inconclusive_even_in_soft_block(kind, monkeypatch):
    from testence.engine import table

    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    writer_events = []
    writer = SimpleNamespace(emit=lambda k, **data: writer_events.append({"kind": k, **data}))
    ex = Actions(engine, writer, "case", plan=PlanSpec.from_dict(document()))

    def broken(*args):
        if kind == "disconnect":
            raise ConnectionError
        if kind == "late":
            return table.sample(None, None, deadline=0)
        return None

    monkeypatch.setattr(engine, "expect_table", broken)
    with pytest.raises(StepFailed):
        with ex.soft("independent comparisons"):
            ex.expect_table(TABLE, assertion_id="before", claim_id="launch")
    assert [e["outcome"] for e in writer_events if e["kind"] == "assertion"] == ["inconclusive"]


def test_text_is_data_and_exact(browser):
    page = browser.native_page()
    text = 'Новое >> "A" \\ ok'
    page.set_content(markup(row(*NEW)))
    page.locator("tbody td").first.evaluate("(el,text)=>el.textContent=text", text)
    browser.expect_table(TABLE, [1], [[text]], 1500)
    with pytest.raises(AssertionError, match="unexpected=1"):
        browser.expect_table(TABLE, [1], [[text.lower()]], 350)


@pytest.fixture(scope="module")
def ledger(tmp_path_factory):
    root = tmp_path_factory.mktemp("table-policy")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    plan = root / "plan.json"
    plan.write_text(json.dumps(document()))
    body = markup(row(*ACTIVE), row(*OLD))
    html = (
        body
        + f"""<button onclick="document.querySelector('tbody').insertAdjacentHTML('beforeend','{row(*NEW)}')">Run</button>"""
    )
    (root / "test_launch.py").write_text(f"""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["launch"])
def test_launch(ex):
    ex.record_browser_context()
    ex.goto({"data:text/html," + html!r}, intent="Open synthetic table")
    table=Target("css","section table")
    ex.expect_table(table,assertion_id="before",claim_id="launch")
    ex.click(Target("css","button"))
    ex.expect_table(table,assertion_id="after",claim_id="launch")
""")
    result = debug(root, "test_launch.py::test_launch")
    assert result["exit_code"] == 0, result["output_tail"]
    return load_plan(plan), load_run(Path(result["run_dir"]))


@pytest.mark.parametrize("method", ["POST", "GET", "UNKNOWN"])
def test_table_read_keeps_other_observations_on_interruption(ledger, method):
    plan, events = ledger
    observation = next(e for e in events if e.get("assertion_id") == "before")
    index = events.index(observation)
    request = {**observation, "kind": "api.request", "method": method, "event_id": "gw0:9999"}
    for pos in (index, index + 1):
        edited = events[:pos] + [request] + events[pos:]
        run = LoadedRun.from_events(edited)
        errors = ui_plan_errors(run, plan)
        assert ui_plan_errors_batch(run, [plan]) == [errors]
        if method == "GET":
            assert not errors
            assert set(ui_steps(edited)) == {"before", "after"}
        else:
            assert set(ui_steps(edited)) == {"after"}
            assert len(errors) == 1 and "before: unexpected test API request" in errors[0]


def test_reviewed_table_cli(ledger):
    plan, events = ledger
    run = LoadedRun.from_events(events)
    assert not run.integrity_errors
    assert run.tests[0].assurance == "verified"
    waits = next(e["by_op"]["expect_table"] for e in events if e["kind"] == "test.waits")
    assert waits["n"] == 2
    assert waits["conditions"] == {"matched": waits["outcomes"]["ok"]}
    assert ui_plan_errors(run, plan) == []
    assert ui_plan_errors_batch(run, [plan]) == [[]]
    operations = [e for e in events if e.get("operation", {}).get("method") == "expect_table"]
    assert len(operations) == 4
    for event in operations:
        validate_document(event, "evidence.schema.json")
        for field in ({"by": "value"}, {"together": "other"}, {"rows": [NEW]}):
            with pytest.raises(DocumentError):
                validate_document(
                    {**event, "operation": {**event["operation"], **field}}, "evidence.schema.json"
                )
    for e in events:
        if (
            e["kind"] in {"test.start", "assertion"}
            or e.get("operation", {}).get("method") == "expect_table"
        ):
            assert PERSON not in json.dumps(e)


@pytest.mark.parametrize(
    "fault",
    [
        "variant",
        "lost_click",
        "api",
        "count",
        "wrong_hash",
        "both_hashes",
        "declaration",
        "no_plan",
        "extra",
        "text",
    ],
)
def test_refuse_substituted_proof(ledger, fault):
    plan, source = ledger
    events = deepcopy(source)
    (start,) = [e for e in events if e["kind"] == "test.start"]
    (check,) = [e for e in events if e.get("assertion_id") == "after" and e["kind"] == "assertion"]
    (entry,) = [a for a in start["assertions"] if a["id"] == "after"]
    if fault == "variant":
        check["variant_id"] = "other"
    elif fault == "lost_click":
        for e in events:
            if e.get("operation", {}).get("method") == "click" and e["kind"] == "step.end":
                e["operation"]["dispatch"] = "not_called"
    elif fault == "api":
        check["oracle_kind"] = "api"
    elif fault == "count":
        check["actual"]["row_count"] = 3.0
    elif fault in ("wrong_hash", "both_hashes"):
        for key in ("expected", "actual"):
            check[key]["table_digest"] = "sha256:" + "1" * 64
        if fault == "both_hashes":
            entry["table"] = check["expected"].copy()
    elif fault == "declaration":
        entry["table"]["row_count"] = 2
    elif fault == "no_plan":
        del entry["table"]
    elif fault == "extra":
        start["assertions"].append({**entry, "claim_id": "other"})
    else:
        for e in events:
            if e.get("step") == check["step"] and "operation" in e:
                e["operation"].update(
                    method="expect_text", producer="testence.dsl.steps.Actions.expect_text"
                )
    run = LoadedRun.from_events(events)
    messages = ui_plan_errors(run, plan)
    assert any(" / after:" in m for m in messages)
    assert ui_plan_errors_batch(run, [plan, plan]) == [messages, messages]
