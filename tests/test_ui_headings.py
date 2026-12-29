"""One browser sample for exact accessible headings in a single document."""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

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
from testence.pytest_plugin import _TestContract
from testence.together import bind
from testence.ui_policy import ui_plan_errors

NAMES = {"venue": "Лесное бистро", "dish": "Суп из грибов"}
FIELDS = {k: Target("role", "heading", name=v) for k, v in NAMES.items()}
VENUE = "<h1>Лесное бистро</h1>"
DISH = "<h2>Суп из грибов</h2>"


def document():
    return {
        "schema": "testence/planspec/2",
        "id": "headings",
        "project_id": "audit",
        "title": "Open the menu",
        "scenarios": [{"id": "one", "title": "Menu", "claims": ["menu"]}],
        "claims": [dict(id="menu", statement="Venue and dish visible together", oracles=["ui"])],
        "assertions": [
            dict(id=k, claim_id="menu", oracle="ui", expected=v) for k, v in NAMES.items()
        ],
        "x-testence-ui": {
            k: dict(
                check="expect_text",
                target=v.describe(),
                together="page",
                actions=[dict(method="click", target="testid='open'")],
            )
            for k, v in FIELDS.items()
        },
    }


@pytest.mark.parametrize(
    "target",
    [
        Target("role", "heading"),
        Target("role", "heading", name=NAMES["dish"], exact=False),
        Target("role", "heading", name=NAMES["dish"], nth=0),
        Target("role", "heading", name="Different"),
        Target("role", "heading", name=NAMES["dish"], within=Target("css", "article")),
        Target("role", "button", name=NAMES["dish"]),
        Target("css", "h2"),
    ],
)
def test_mixed_or_loose_heading_plan_rejected(target):
    doc = document()
    doc["x-testence-ui"]["dish"]["target"] = target.describe()
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize(
    "name", ["Лесное бистро", "Лесное  бистро", "Лесное\u200b бистро", "Лесное\ufeffбистро"]
)
def test_one_heading_cannot_satisfy_two_declarations(name):
    doc = document()
    doc["assertions"][1]["expected"] = name
    doc["x-testence-ui"]["dish"]["target"] = Target("role", "heading", name=name).describe()
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


def test_bind_requires_every_exact_planned_heading():
    plan = PlanSpec.from_dict(document())
    root, checks = bind(plan, "page", dict(reversed(FIELDS.items())))
    assert root == Target("css", ":root")
    assert [c.target for c in checks] == list(FIELDS.values())
    for bad in ({"venue": FIELDS["venue"]}, {**FIELDS, "dish": FIELDS["venue"]}):
        with pytest.raises(ValueError):
            bind(plan, "page", bad)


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
    context = _TestContract(plan, "plan.json", ("menu",), "one", {})
    events = [dict(kind="test.start", **context.ledger_context())]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    return Actions(browser, writer, "case", plan=plan), events


@pytest.mark.parametrize(
    ("html", "failed", "reason"),
    [
        (VENUE, {"dish"}, "mismatch"),
        (DISH, {"venue"}, "mismatch"),
        ("<main>404</main>", set(FIELDS), "mismatch"),
        (VENUE + DISH + DISH, {"dish"}, "ambiguous"),
        (VENUE + DISH + '<h2 style="opacity:0">Суп из грибов</h2>', {"dish"}, "ambiguous"),
        (VENUE + '<h2 aria-label="Суп из грибов">Суп</h2>', {"dish"}, "mismatch"),
        (VENUE + '<h2 aria-label="Суп">Суп из грибов</h2>', {"dish"}, "mismatch"),
        (
            VENUE + '<h2 aria-label="Суп из грибов">Суп<span hidden> из грибов</span></h2>',
            {"dish"},
            "mismatch",
        ),
        (VENUE + "<p>Суп из грибов</p>", {"dish"}, "mismatch"),
        (VENUE + "<h2 hidden>Суп из грибов</h2>", {"dish"}, "mismatch"),
        (VENUE + "<h2 aria-hidden='true'>Суп из грибов</h2>", {"dish"}, "mismatch"),
        (VENUE + '<iframe srcdoc="<h2>Суп из грибов</h2>"></iframe>', {"dish"}, "mismatch"),
    ],
)
def test_heading_must_be_named_rendered_and_unique(observed, browser, html, failed, reason):
    ex, events = observed
    browser.native_page().set_content(html)
    with pytest.raises(StepFailed):
        ex.expect_together("page", FIELDS, timeout_ms=300)
    checks = [e for e in events if e["kind"] == "assertion"]
    assert {e["assertion_id"] for e in checks if e["outcome"] == "failed"} == failed
    assert {e["assertion_id"] for e in checks if e["outcome"] == "passed"} == FIELDS.keys() - failed
    assert {e["actual"]["error"] for e in checks if e["outcome"] == "failed"} == {reason}
    assert list(ui_steps(events)) == list(FIELDS)


def test_alternating_screens_cannot_combine_successes(observed, browser):
    ex, events = observed
    page = browser.native_page()
    page.set_content(VENUE)
    page.evaluate(
        """([a,b]) => {
        let n=0
        function flip(){
            document.body.innerHTML=n++%2?a:b
            window.turn=requestAnimationFrame(flip)
        }
        flip()
    }""",
        [VENUE, DISH],
    )
    try:
        with pytest.raises(StepFailed):
            ex.expect_together("page", FIELDS, timeout_ms=350)
    finally:
        page.evaluate("cancelAnimationFrame(window.turn)")
    assert sorted(e["outcome"] for e in events if e["kind"] == "assertion") == ["failed", "passed"]


def test_fixed_headings_need_no_box_on_the_document_root(observed, browser):
    ex, events = observed
    page = browser.native_page()
    page.set_content(
        "<!doctype html><style>body{margin:0} h1,h2{position:fixed} h2{top:100px}</style>"
        + VENUE
        + DISH
    )
    assert not page.locator("html").is_visible()
    for target in FIELDS.values():
        browser.expect_text(target, target.name, timeout_ms=600)
    ex.expect_together("page", FIELDS, timeout_ms=600)
    assert list(ui_steps(events)) == list(FIELDS)


def test_new_document_content_uses_native_roles(observed, browser):
    ex, events = observed
    page = browser.native_page()
    page.set_content("<main>Loading</main>")
    markup = VENUE + '<div role="heading" aria-level="2">Суп <b>из грибов</b></div>'
    page.evaluate("html=>{setTimeout(()=>document.body.innerHTML=html,80)}", markup)
    ex.expect_together("page", FIELDS, timeout_ms=1500)
    assert list(ui_steps(events)) == list(FIELDS)


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    root = tmp_path_factory.mktemp("headings")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (root / "plan.json").write_text(json.dumps(document()))
    html = (
        '<button data-testid="open" onclick="document.querySelector(\'main\').hidden=false">Open</button>'
        f"<main hidden>{VENUE}{DISH}</main>"
    )
    url = "data:text/html;charset=utf-8," + quote(html)
    (root / "test_menu.py").write_text(
        f"""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["menu"])
def test_menu(ex):
    ex.goto({url!r})
    ex.click(Target("testid","open"))
    ex.expect_together("page",{{k:Target("role","heading",name=v) for k,v in {NAMES!r}.items()}})
""",
        encoding="utf-8",
    )
    result = debug(root, "test_menu.py::test_menu")
    assert result["exit_code"] == 0, result["output_tail"]
    return load_plan(root / "plan.json"), load_run(Path(result["run_dir"]))


def test_review(replay):
    plan, events = replay
    run = LoadedRun.from_events(events)
    assert run.tests[0].assurance == "verified"
    assert not ui_plan_errors(run, plan)
    assert list(ui_steps(events)) == list(FIELDS)


@pytest.mark.parametrize("owner", ["other", "", None, 1, []])
def test_forged_cross_claim_group_cannot_produce_ui_steps(replay, owner):
    _, original = replay
    events = deepcopy(original)
    for event in events:
        if event.get("assertion_id") == "dish":
            event["claim_id"] = owner
        for field in event.get("assertions", []):
            if field.get("id") == "dish":
                field["claim_id"] = owner
    assert not ui_steps(events)


@pytest.mark.parametrize("ungrouped", [True, False])
def test_duplicate_declaration_cannot_produce_ui_steps(replay, ungrouped):
    _, original = replay
    events = deepcopy(original)
    declared = next(e["assertions"] for e in events if e["kind"] == "test.start")
    extra = deepcopy(declared[0])
    if ungrouped:
        extra.pop("simultaneous")
    declared.insert(0, extra)
    assert not ui_steps(events)


@pytest.mark.parametrize(
    "fault", ["missing", "foreign", "root", "target", "text", "context", "action", "source"]
)
def test_partial_or_misdirected_proof_rejected(replay, fault):
    plan, original = replay
    events = deepcopy(original)
    dish = next(e for e in events if e["kind"] == "assertion" and e["assertion_id"] == "dish")
    if fault == "missing":
        events.remove(dish)
    elif fault == "foreign":
        dish["proof_id"] = "other"
    elif fault == "root":
        next(e for e in events if e["kind"] == "step.start" and e["step"] == dish["step"])[
            "target"
        ] = "css='main'"
    elif fault == "source":
        dish["oracle_kind"] = "api"
    elif fault == "target":
        dish["expected"]["target"] = FIELDS["venue"].describe()
    elif fault == "text":
        dish["expected"]["text"] = NAMES["venue"]
    else:
        for e in events:
            if e.get("operation", {}).get("method") == "click":
                if fault == "action":
                    e["target"] = "testid='foreign'"
                else:
                    e["operation"]["browser_context"] = "other"
    assert ui_plan_errors(LoadedRun.from_events(events), plan)
