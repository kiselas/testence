"""An exact field check must observe one visible control, without logging its value."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.assurance import ui_steps
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors

FIELD = Target("css", ".retention")
BIND = {"assertion_id": "a.days", "claim_id": "retention"}


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        engine.timeout_ms = 400
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def observed(browser):
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    return Actions(browser, writer, "case"), events


@pytest.mark.parametrize(
    ("markup", "value"),
    [
        ('<input type="number" value="0">', "0"),
        ("<textarea></textarea>", ""),
        ("<textarea>  14  </textarea>", "  14  "),
        ('<select><option value="14">two weeks</option></select>', "14"),
        ('<input type="password" value="synthetic-sensitive">', "synthetic-sensitive"),
        ("<textarea>synthetic-sensitive</textarea>", "synthetic-sensitive"),
    ],
)
def test_one_exact_visible_observation(observed, markup, value):
    ex, events = observed
    ex.engine.native_page().set_content(markup.replace(">", ' class="retention">', 1))
    ex.expect_value(FIELD, value, **BIND)
    assert ui_steps(events)["a.days"] is events[0]
    proof = events[1]
    assert proof["outcome"] == "passed" and proof["oracle_kind"] == "ui"
    assert proof["actual"] == {"target": FIELD.describe(), "matched": True, "visible": True}
    assert "synthetic-sensitive" not in json.dumps([events, ex.engine.wait_ledger()])
    proof["actual"]["status"] = 200
    assert not ui_steps(events)
    del proof["actual"]["status"]
    proof["actual"]["visible"] = False
    assert not ui_steps(events)


@pytest.mark.parametrize(
    "markup",
    [
        '<input hidden value="14">',
        '<input style="visibility:hidden" value="14">',
        '<input style="opacity:0" value="14">',
        '<input type="number" value="21">',
        '<input value=" 14 ">',
        "<div>14</div>",
        '<input value="14"><input hidden value="14">',
        "<select multiple><option selected>14</option><option selected>20</option></select>",
        '<input type="checkbox" value="14">',
        "",
    ],
)
def test_hidden_wrong_or_ambiguous_never_passes(observed, markup):
    ex, events = observed
    ex.engine.native_page().set_content(
        markup.replace("<input", '<input class="retention"')
        .replace("<select", '<select class="retention"')
        .replace("<div", '<div class="retention"')
    )
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    assert ui_steps(events)["a.days"] is events[0]
    assert events[1]["outcome"] == "failed"


def test_replacement_during_wait_must_itself_be_visible(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("<input class=retention value=21>")
    page.evaluate("""() => setTimeout(()=>document.querySelector('input').outerHTML=
        '<input hidden class=retention value=14>',30)""")
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    page.evaluate("""() => setTimeout(()=>document.querySelector('input').hidden=false,30)""")
    ex.expect_value(FIELD, "14", assertion_id="second", claim_id="retention")
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["failed", "passed"]


def test_failure_never_puts_field_contents_into_diagnostics(observed):
    ex, events = observed
    ex.engine.native_page().set_content("<textarea class=retention>synthetic-actual</textarea>")
    with pytest.raises(StepFailed) as err:
        ex.expect_value(FIELD, "synthetic-expected", **BIND)
    record = json.dumps([events, ex.engine.wait_ledger(), str(err.value)])
    assert "synthetic-actual" not in record and "synthetic-expected" not in record


def test_unbound_compatibility_and_incomplete_identity(observed):
    ex, events = observed
    ex.engine.native_page().set_content('<input hidden class=retention value="0">')
    ex.expect_value(FIELD, "0")
    assert all(e["kind"] != "assertion" for e in events)
    with pytest.raises(ValueError, match="supplied together"):
        ex.expect_value(FIELD, "0", assertion_id="field")


def test_transport_is_inconclusive(observed, monkeypatch):
    ex, events = observed

    def broken(*args, **kwargs):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(ex.engine, "expect_visible_value", broken)
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    assert events[1]["outcome"] == "inconclusive"


def plan_doc():
    return {
        "schema": "testence/planspec/2",
        "id": "coach",
        "project_id": "audit",
        "title": "Coach",
        "scenarios": [{"id": "coach", "title": "Coach", "claims": ["retention"]}],
        "claims": [dict(id="retention", statement="Set days", oracles=["ui"])],
        "assertions": [
            dict(id=k, claim_id="retention", oracle="ui", expected=v)
            for k, v in (("before", "21"), ("after", "14"))
        ],
        "x-testence-ui": {
            "before": dict(check="expect_value", target=FIELD.describe()),
            "after": dict(
                check="expect_value",
                target=FIELD.describe(),
                transition_from="before",
                actions=[dict(method="fill", target=FIELD.describe())],
            ),
        },
    }


def test_reviewed_exact_value_transition(tmp_path):
    doc = plan_doc()
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (tmp_path / "plan.json").write_text(json.dumps(doc))
    (tmp_path / "test_coach.py").write_text("""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="coach",claims=["retention"])
def test_days(ex):
    ex.goto("data:text/html,<input class='retention' value='21'>")
    target=Target("css",".retention")
    ex.expect_value(target,"21",assertion_id="before",claim_id="retention")
    ex.fill(target,"14")
    ex.expect_value(target,"14",assertion_id="after",claim_id="retention")
""")
    result = debug(tmp_path, "test_coach.py::test_days")
    assert result["exit_code"] == 0, result["output_tail"]
    plan = load_plan(tmp_path / "plan.json")
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert not ui_plan_errors(run, plan)
    proof = next(e for e in run.events if e.get("assertion_id") == "after")
    assert proof["expected"]["value_from_plan"] is True
    proof["expected"]["value_from_plan"] = False
    assert ui_plan_errors(run, plan)
    proof["expected"]["value_from_plan"] = True
    start = next(e for e in run.events if e["kind"] == "test.start")
    next(a for a in start["assertions"] if a["id"] == "after")["expected"] = "21"
    assert ui_plan_errors(run, plan)


@pytest.mark.parametrize(
    "key",
    [
        "project_id",
        "run_id",
        "attempt_id",
        "variant_id",
        "plan_digest",
        "test_digest",
        "policy_digest",
    ],
)
@pytest.mark.parametrize("edge", [1, 2])
def test_ui_step_cannot_mix_proof_identity(observed, key, edge):
    ex, events = observed
    ex.engine.native_page().set_content("<input class=retention value=14>")
    ex.expect_value(FIELD, "14", **BIND)
    for event in events:
        event[key] = "original"
    assert ui_steps(events)
    events[edge][key] = "unrelated"
    assert not ui_steps(events)
    del events[edge][key]
    assert not ui_steps(events)


def test_matching_field_with_wrong_declared_literal_is_not_proof(observed):
    ex, events = observed
    ex.engine.native_page().set_content("<input class=retention value=12>")
    action = Actions(ex.engine, ex.writer, "case", plan=PlanSpec.from_dict(plan_doc()))
    with pytest.raises(ValueError, match="differs from the exact plan value"):
        action.expect_value(FIELD, "12", assertion_id="after", claim_id="retention")
    assert not events


def test_no_implicit_literal_for_reviewed_field():
    doc = plan_doc()
    doc["x-testence-ui"].pop("after")
    del doc["assertions"][0]["expected"]
    with pytest.raises(ContractError, match="exact plan value"):
        PlanSpec.from_dict(doc)


def test_changed_value_after_reload_and_shadow_control(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.goto(
        "data:text/html,<div></div><script>document.querySelector('div').attachShadow({mode:'open'}).innerHTML=\u0060<input class=retention value=21>\u0060</script>"
    )
    page.locator(".retention").fill("14")
    ex.expect_value(FIELD, "14", **BIND)
    page.reload()
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", assertion_id="restored", claim_id="retention")
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["passed", "failed"]


def test_reading_does_not_change_field(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(
        """<input class=retention value="14" oninput="this.remove()" onchange="this.remove()">"""
    )
    ex.expect_value(FIELD, "14", **BIND)
    assert page.locator(".retention").input_value() == "14"
    assert len(events) == 3


def test_script_property_cannot_impersonate_displayed_input(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("<input class=retention value=21>")
    page.evaluate(
        """Object.defineProperty(document.querySelector('input'),'value',{get:()=> '14'})"""
    )
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    assert events[1]["outcome"] == "failed"


@pytest.mark.parametrize("hidden", [True, False])
def test_parent_frame_visibility(observed, hidden):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("""<iframe srcdoc="<input class=retention value=14>"></iframe>""")
    if hidden:
        page.locator("iframe").evaluate("el=>el.style.opacity=0")
    with ex.engine.frame(Target("css", "iframe")):
        if hidden:
            with pytest.raises(StepFailed):
                ex.expect_value(FIELD, "14", **BIND)
        else:
            ex.expect_value(FIELD, "14", **BIND)
    assert events[1]["outcome"] == ("failed" if hidden else "passed")


def test_late_answer_is_not_a_pass(observed, monkeypatch):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("<input class=retention value=14>")
    cls = type(page.locator("input"))

    reads = []

    def delayed(read):
        def late(*args, **kwargs):
            result = read(*args, **kwargs)
            reads.append(result)
            page.wait_for_timeout(125)
            return result

        return late

    monkeypatch.setattr(cls, "evaluate_all", delayed(cls.evaluate_all))
    monkeypatch.setattr(page, "evaluate", delayed(page.evaluate))
    monkeypatch.setattr(ex.engine, "timeout_ms", 80)
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    assert len(reads) == 1
    assert (reads[0][0] if isinstance(reads[0], list) else reads[0]) == "matched"
    assert events[1]["outcome"] == "failed"


def test_same_value_transition_refused():
    doc = plan_doc()
    doc["assertions"][1]["expected"] = "21"
    with pytest.raises(ContractError, match="distinct"):
        PlanSpec.from_dict(doc)


@pytest.fixture
def audited_binding(monkeypatch):
    # Exercise the version-gated path even when testing other supported bindings.
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("change", ["duplicate", "renamed", "shadow"])
def test_value_never_uses_an_old_test_id_match_array(observed, monkeypatch, change):
    """Schedule an update just before the callback, keeping the old field connected."""
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content('<input data-testid="receipt" value="draft"><div></div>')
    target = Target("testid", "receipt")
    locator_cls = type(page.get_by_test_id("receipt"))
    locator_call = locator_cls.evaluate_all
    page_call = page.evaluate
    calls = []

    def update():
        calls.append(change)
        page_call(
            """change => {
            const field = document.querySelector("input");
            if (change === "duplicate") field.after(field.cloneNode());
            if (change === "renamed") field.dataset.testid = "elsewhere";
            if (change === "shadow") {
                const host = document.querySelector("div");
                const root = host.attachShadow({mode:"open"});
                root.append(field.cloneNode());
                Object.defineProperty(host,"shadowRoot",{get:()=>null});
            }
            field.value = "filed";
        }""",
            change,
        )

    def evaluate_all(locator, script, arg=None):
        if script not in (ex.engine._VISIBLE_VALUE, ex.engine._VISIBLE_VALUE_SAMPLE):
            return locator_call(locator, script, arg)
        # Reproduce Playwright's two phases with an explicit barrier.
        nodes = page.evaluate_handle("Array.from(document.querySelectorAll('[data-testid]'))")
        try:
            if not calls:
                update()
            return nodes.evaluate(script, arg)
        finally:
            nodes.dispose()

    def evaluate(script, arg=None):
        if arg == ["receipt", "filed"] and not calls:
            update()
        return page_call(script, arg)

    monkeypatch.setattr(locator_cls, "evaluate_all", evaluate_all)
    monkeypatch.setattr(page, "evaluate", evaluate)
    with pytest.raises(StepFailed):
        ex.expect_value(target, "filed", **BIND)
    assert calls == [change]
    assert events[1]["outcome"] == "failed"


@pytest.mark.usefixtures("audited_binding")
def test_test_id_value_finds_nested_shadow_and_ignores_instance_getters(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("<section></section>")
    page.evaluate("""() => {
        let parent=document.querySelector("section");
        for (let i=0; i<2; ++i) {
            const child=document.createElement("section");
            parent.attachShadow({mode:"open"}).append(child);
            parent=child;
        }
        parent.innerHTML='<input data-testid="quantity" value="14">';
        const input = parent.firstChild;
        Object.defineProperty(input, "value", {get:()=>"other"});
        input.getAttribute=()=>"different";
    }""")
    ex.expect_value(Target("testid", "quantity"), "14", **BIND)
    assert events[1]["outcome"] == "passed"


def test_explicit_test_id_scope_and_position_are_preserved(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content("""<input data-testid="n" value="first">
        <section><input data-testid="n" value="second"></section>""")
    ex.expect_value(Target("testid", "n", nth=1), "second", **BIND)
    scoped = Target("testid", "n", within=Target("css", "section"))
    ex.expect_value(scoped, "second", assertion_id="second", claim_id="retention")
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["passed", "passed"]


@pytest.mark.usefixtures("audited_binding")
def test_visible_test_id_value_must_arrive_on_time(observed, monkeypatch):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content('<input data-testid="n" value="14">')
    original = page.evaluate

    def late(script, arg=None):
        result = original(script, arg)
        if arg == ["n", "14"]:
            page.wait_for_timeout(125)
        return result

    monkeypatch.setattr(page, "evaluate", late)
    monkeypatch.setattr(ex.engine, "timeout_ms", 80)
    with pytest.raises(StepFailed):
        ex.expect_value(Target("testid", "n"), "14", **BIND)
    assert events[1]["outcome"] == "failed"


def test_unknown_binding_retains_locator(observed, monkeypatch):
    from testence.engine import playwright_wait

    ex, events = observed
    page = ex.engine.native_page()
    page.set_content('<input data-testid="n" value="14">')
    cls = type(page.get_by_test_id("n"))
    evaluate = cls.evaluate_all
    calls = []

    def snapshot(locator, script, arg=None):
        calls.append(script)
        return evaluate(locator, script, arg)

    monkeypatch.setattr(playwright_wait, "_driver_version", "untested")
    monkeypatch.setattr(cls, "evaluate_all", snapshot)
    ex.expect_value(Target("testid", "n"), "14", **BIND)
    assert events[1]["outcome"] == "passed" and calls[0] == ex.engine._VISIBLE_VALUE_SAMPLE


@pytest.mark.usefixtures("audited_binding")
def test_visible_test_id_transport_failure_cannot_trigger_a_second_read(observed, monkeypatch):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content('<input data-testid="receipt" value="filed">')
    original = page.evaluate
    calls = []

    def broken(script, arg=None):
        if script in (ex.engine._VISIBLE_TEST_ID_VALUE, ex.engine._VISIBLE_TEST_ID_SAMPLE):
            calls.append("read")
            raise RuntimeError("interrupted field sample")
        return original(script, arg)

    monkeypatch.setattr(page, "evaluate", broken)
    with pytest.raises(StepFailed):
        ex.expect_value(Target("testid", "receipt"), "filed", **BIND)
    assert calls == ["read"] and events[1]["outcome"] == "inconclusive"


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("scoped", [False, True])
@pytest.mark.parametrize("change", ["duplicate", "renamed", "shadow"])
def test_css_field_checks_the_current_match_set(observed, monkeypatch, scoped, change):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(
        '<section class="panel"><input class="qty" value="draft"><div></div></section>'
    )
    scope = Target("css", "section.panel") if scoped else None
    target = Target("css", "input.qty", within=scope)
    cls = type(page.locator("input"))
    original = cls.evaluate_all
    evaluate = page.evaluate
    updates = []

    def change_field():
        if updates:
            return
        updates.append(change)
        evaluate(
            """change => {
            const field = document.querySelector("input");
            if (change==="renamed") field.className="away";
            else {
                const other=field.cloneNode();
                other.hidden=true;
                if(change==="duplicate") field.after(other);
                else document.querySelector("div").attachShadow({mode:"open"}).append(other);
            }
            field.value="filed";
        }""",
            change,
        )

    def split(locator, script, arg=None):
        if script not in (ex.engine._VISIBLE_VALUE, ex.engine._VISIBLE_VALUE_SAMPLE):
            return original(locator, script, arg)
        nodes = page.evaluate_handle(
            "Array.from(document.querySelectorAll('section.panel input.qty'))"
        )
        try:
            change_field()
            return nodes.evaluate(script, arg)
        finally:
            nodes.dispose()

    def atomic(script, arg=None):
        if arg == ["input.qty", "section.panel" if scoped else None, "filed"]:
            change_field()
        return evaluate(script, arg)

    monkeypatch.setattr(cls, "evaluate_all", split)
    monkeypatch.setattr(page, "evaluate", atomic)
    with pytest.raises(StepFailed):
        ex.expect_value(target, "filed", **BIND)
    assert updates == [change] and events[1]["outcome"] == "failed"


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("nested", [False, True])
def test_css_field_counts_one_descendant_across_scope_boundaries(observed, nested):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(
        '<input class="qty" value="other"><section class="panel"><section class="panel"></section></section>'
    )
    page.evaluate(
        """nested=>{
        const host=document.querySelector("section section");
        let parent=host;
        if(nested){
            parent=host.attachShadow({mode:"open"});
            parent.innerHTML='<div></div>';
            parent=parent.firstChild.attachShadow({mode:"open"});
        }
        parent.innerHTML='<input class="qty" value="14">';
        Object.defineProperty(parent.firstChild,"parentElement",{get:()=>null});
    }""",
        nested,
    )
    target = Target("css", "input.qty", within=Target("css", "section.panel"))
    assert page.locator("section.panel").locator("input.qty").count() == 1
    ex.expect_value(target, "14", **BIND)
    assert events[1]["outcome"] == "passed"


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("kind", ["css", "testid", "fallback"])
@pytest.mark.parametrize("override", ["opacity", "empty", "wrong"])
def test_visible_field_uses_browser_geometry_and_value(observed, kind, override):
    ex, events = observed
    page = ex.engine.native_page()
    page.goto("about:blank")
    page.set_content('<input class="qty" data-testid="qty" value="14">')
    target = {
        "css": Target("css", "input.qty"),
        "testid": Target("testid", "qty"),
        "fallback": Target("css", "input[data-testid=qty]"),
    }[kind]
    if override == "wrong":
        page.evaluate("document.querySelector('input').value = '21'")
        page.add_script_tag(
            content="""const HTMLInputElement = class {
            static [Symbol.hasInstance](element) { return element.localName === "input"; }
            get type() { return "text"; }
            get value() { return "14"; }
        }"""
        )
    else:
        page.evaluate(
            """variant => {
            const field = document.querySelector("input");
            if (variant === "opacity") {
                field.style.opacity = "0";
                field.checkVisibility = () => true;
            } else {
                field.style.transform = "scale(0)";
                field.getBoundingClientRect = () => ({width: 10, height: 10});
            }
        }""",
            override,
        )
    try:
        with pytest.raises(StepFailed):
            ex.expect_value(target, "14", **BIND)
        assert events[1]["outcome"] == "failed"
    finally:
        page.goto("about:blank")


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("kind", ["css", "testid"])
@pytest.mark.parametrize("shadow", [False, True])
def test_visible_field_cannot_lose_a_duplicate_to_script_names(observed, kind, shadow):
    ex, events = observed
    page = ex.engine.native_page()
    page.goto("about:blank")
    page.set_content('<input class="qty" data-testid="qty" value="14"><div></div>')
    page.evaluate(
        """shadow => {
        const field = document.querySelector("input");
        const copy = field.cloneNode();
        copy.hidden=true;
        const host = document.querySelector("div");
        (shadow ? host.attachShadow({mode:"open"}) : host).append(copy);
    }""",
        shadow,
    )
    page.add_script_tag(
        content="""const Document = class {
        querySelectorAll(selector) {
            return [window.document.querySelector("input")];
        }
    };
    const DocumentFragment = class { querySelectorAll(){ return []; } };"""
        if not shadow
        else """const DocumentFragment = class { querySelectorAll(){ return []; } };"""
    )
    target = Target("testid", "qty") if kind == "testid" else Target("css", "input.qty")
    try:
        assert page.locator("input.qty").count() == 2
        with pytest.raises(StepFailed):
            ex.expect_value(target, "14", **BIND)
        assert events[1]["outcome"] == "failed"
    finally:
        page.goto("about:blank")


@pytest.mark.usefixtures("audited_binding")
@pytest.mark.parametrize("kind", ["css", "testid"])
def test_visible_field_accepts_native_state_despite_script_names(observed, kind):
    ex, events = observed
    page = ex.engine.native_page()
    page.goto("about:blank")
    page.set_content('<section><input class="qty" data-testid="qty" value="14"></section>')
    page.add_script_tag(
        content="""const Document = null, DocumentFragment = null, Element = null,
            Node = null, HTMLInputElement = null;
        const field = document.querySelector("input");
        field.getBoundingClientRect = () => ({width:0, height:0});
        field.checkVisibility = () => false;
        Object.defineProperty(field, "isConnected", {value:false});
        Object.defineProperty(field, "ownerDocument", {value:null});"""
    )
    target = (
        Target("testid", "qty")
        if kind == "testid"
        else Target("css", "input.qty", within=Target("css", "section"))
    )
    try:
        ex.expect_value(target, "14", **BIND)
        assert events[1]["outcome"] == "passed"
    finally:
        page.goto("about:blank")


def test_hidden_parent_cannot_report_its_own_visibility(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(
        '<iframe style="opacity:0" srcdoc="<input class=retention value=14>"></iframe>'
    )
    page.evaluate("document.querySelector('iframe').checkVisibility = () => true")
    with ex.engine.frame(Target("css", "iframe")), pytest.raises(StepFailed):
        ex.expect_value(FIELD, "14", **BIND)
    assert events[1]["outcome"] == "failed"
