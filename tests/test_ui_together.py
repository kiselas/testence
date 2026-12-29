"""An accepted group has distinct proofs sampled under one owner and deadline."""

import json
import time
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from playwright.sync_api import Locator, Page

from testence.assurance import evaluate_attempt, ui_steps
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.protocol import SplitRow
from testence.engine.row import decode, sample
from testence.evidence import EvidenceWriter
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.pytest_plugin import _TestContract
from testence.ui_policy import ui_plan_errors

ROW = Target("testid", "reward")
BUTTON = Target("css", "button", within=ROW)
FIELDS = {"status": Target("css", ".state", within=ROW), "caption": BUTTON, "available": BUTTON}
MARKUP = (
    '<article data-testid="reward"><span class="state">Ready</span><button>Use</button></article>'
)
METHODS = {"status": "expect_text", "caption": "expect_text", "available": "expect_enabled"}


def plan_doc():
    return {
        "schema": "testence/planspec/2",
        "id": "rows",
        "project_id": "audit",
        "title": "Rewards",
        "scenarios": [{"id": "one", "title": "One reward", "claims": ["reward"]}],
        "claims": [dict(id="reward", statement="Review one reward", oracles=["ui"])],
        "assertions": [
            dict(id=k, claim_id="reward", oracle="ui", expected=v)
            for k, v in (("status", "Ready"), ("caption", "Use"), ("available", "enabled"))
        ],
        "x-testence-ui": {
            k: dict(
                check=METHODS[k],
                target=v.describe(),
                together="offer",
                actions=[dict(method="click", target="testid='issue'")],
            )
            for k, v in FIELDS.items()
        },
    }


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
    plan = PlanSpec.from_dict(plan_doc())
    events = [
        dict(
            kind="test.start",
            **_TestContract(plan, "plan.json", ("reward",), "one", {}).ledger_context(),
        )
    ]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    browser.native_page().set_content(MARKUP)
    return Actions(browser, cast(EvidenceWriter, writer), "case", plan=plan), events


@pytest.mark.parametrize(
    ("damage", "failed"),
    [
        ("document.querySelector('.state').textContent='Spent'", {"status"}),
        ("document.querySelector('button').disabled=true", {"available"}),
        ("document.querySelector('button').setAttribute('aria-label','Wrong')", {"caption"}),
        ("document.querySelector('button').setAttribute('aria-disabled','true')", {"available"}),
        ("document.querySelector('button').textContent='Refund'", {"caption"}),
        ("document.querySelector('.state').style.opacity=0", {"status"}),
        ("document.querySelector('button').hidden=true", {"available", "caption"}),
        (
            "document.querySelector('.state').insertAdjacentHTML('afterend','<span class=state hidden>Ready</span>')",
            {"status"},
        ),
        (
            "const row=document.querySelector('article'); row.after(row.cloneNode(true))",
            set(FIELDS),
        ),
        (
            "const b=document.querySelector('button');document.body.appendChild(b)",
            {"available", "caption"},
        ),
        ("document.body.replaceChildren()", set(FIELDS)),
    ],
)
def test_one_snapshot_reports_each_property(observed, damage, failed):
    ex, events = observed
    ex.engine.native_page().evaluate("()=>{" + damage + "}")
    with pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS, timeout_ms=170)
    proofs = [e for e in events if e["kind"] == "assertion"]
    assert {e["assertion_id"] for e in proofs if e["outcome"] == "failed"} == failed
    assert {e["assertion_id"] for e in proofs if e["outcome"] == "passed"} == FIELDS.keys() - failed
    assert set(ui_steps(events)) == set(FIELDS)


def test_remount_and_order_independent_mapping(observed):
    ex, events = observed
    ex.engine.native_page().evaluate("""() => {
        const row=document.querySelector('article'), fresh=row.cloneNode(true)
        row.querySelector('button').disabled=true
        setTimeout(()=>row.replaceWith(fresh),75)
    }""")
    ex.expect_together("offer", dict(reversed(FIELDS.items())), timeout_ms=1300)
    assert list(ui_steps(events)) == list(FIELDS)
    assert all(e.get("outcome", "passed") == "passed" for e in events)
    entry = ex.engine.wait_ledger()[-1]
    assert entry["op"] == "observe_together" and entry["condition"] == "matched"
    samples, changes, split = entry["row_samples"]
    assert 0 <= changes < samples and split == 0


def test_split_frames_never_add_up(observed):
    ex, events = observed
    ex.engine.native_page().evaluate("""() => {
        const b=document.querySelector('button'), s=document.querySelector('.state')
        function frame(){
            if(!b.isConnected)return
            b.disabled=!b.disabled
            s.textContent=b.disabled?'Ready':'Spent'
            requestAnimationFrame(frame)
        }
        frame()
    }""")
    with pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS, timeout_ms=280)
    assert set(ui_steps(events)) == set(FIELDS)
    assert [e["assertion_id"] for e in events if e.get("outcome") == "failed"] in (
        ["status"],
        ["available"],
    )
    entry = ex.engine.wait_ledger()[-1]
    assert entry["op"] == "observe_together" and entry["condition"] == "mismatch"
    samples, changes, split = entry["row_samples"]
    # A busy browser can sample the same animation phase on every poll.
    assert 0 <= changes < samples and split == int(changes > 0)
    assert ("Each field matched separately" in events[-1]["error"]) == bool(split)


@pytest.mark.parametrize("split", [False, True])
def test_only_the_failing_sample_controls_step_and_assertions(observed, monkeypatch, split):
    ex, events = observed
    last = ["mismatch", None, None]
    result = SplitRow(last) if split else last
    monkeypatch.setattr(ex.engine, "observe_together", lambda *_: result)
    with pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS)
    assert events[-1]["status"] == "fail"
    assert ("Each field matched separately" in events[-1]["error"]) == split
    assert "status (mismatch)" in events[-1]["error"]
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == [
        "failed",
        "passed",
        "passed",
    ]
    assert list(ui_steps(events)) == list(FIELDS)


@pytest.mark.parametrize(
    "values",
    [
        SplitRow([None, None, None]),
        SplitRow(["ambiguous", None, None]),
        SplitRow(["mismatch", "ambiguous", "ambiguous"]),
        [None, "ambiguous", None],
        [None, "mismatch", "ambiguous"],
        [None, None, "ambiguous"],
    ],
)
def test_impossible_sample_is_inconclusive(observed, monkeypatch, values):
    ex, events = observed
    monkeypatch.setattr(ex.engine, "observe_together", lambda *_: values)
    with pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS)
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["inconclusive"] * 3
    assert "Each field matched separately" not in events[-1]["error"]


def test_unavailable_transport_cannot_be_a_ui_failure(observed, monkeypatch):
    ex, events = observed

    def broken(*args):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(ex.engine, "observe_together", broken)
    with pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS)
    assert set(ui_steps(events)) == set(FIELDS)
    assert {e["outcome"] for e in events if e["kind"] == "assertion"} == {"inconclusive"}


@pytest.mark.parametrize(
    "damage", ["missing", "extra", "scope", "position", "wrong", "group", "unbound"]
)
def test_input_invalid_before_engine(observed, damage):
    ex, events = observed
    fields = FIELDS.copy()
    group = "offer"
    if damage == "missing":
        del fields["caption"]
    if damage == "extra":
        fields["other"] = BUTTON
    if damage == "scope":
        fields["caption"] = Target("css", "button", within=Target("testid", "other"))
    if damage == "position":
        fields["caption"] = Target("css", "button", nth=0, within=ROW)
    if damage == "wrong":
        fields["caption"] = Target("css", "span", within=ROW)
    if damage == "group":
        group = "other"
    if damage == "unbound":
        ex = Actions(ex.engine, ex.writer, "case")
    with pytest.raises(ValueError):
        ex.expect_together(group, fields)
    assert len(events) == 1


@pytest.mark.parametrize(
    "damage", ["missing", "collision", "singleton", "unsupported", "state", "dependency", "empty"]
)
def test_plan_errors(damage):
    doc = plan_doc()
    rules = doc["x-testence-ui"]
    if damage == "missing":
        del doc["assertions"][0]["expected"]
    if damage == "collision":
        rules["status"]["target"] = BUTTON.describe()
    if damage == "singleton":
        rules["caption"]["together"] = "own"
    if damage == "unsupported":
        rules["status"]["check"] = "expect_visible"
    if damage == "state":
        doc["assertions"][-1]["expected"] = "disabled"
    if damage == "dependency":
        rules["available"]["actions_after"] = "caption"
    if damage == "empty":
        rules["caption"]["together"] = ""
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize("misses", [0, 1, 6, 7, 9])
def test_ready_row_never_pauses_and_replacements_have_bounded_fast_polls(misses):
    pauses: list[float] = []
    flags = iter(["row,v0"] * misses + ["row,v0,v1"])
    page = cast(Page, SimpleNamespace(wait_for_timeout=pauses.append))
    scan = cast(Locator, SimpleNamespace(get_attribute=lambda attr, timeout: next(flags)))
    assert sample(page, scan, [1, 2], time.monotonic() + 2) == [None, None]
    assert pauses == ([12] * 6 + [40] * 3)[:misses]


def test_last_timely_sample_only(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("testence.engine.row.time", SimpleNamespace(monotonic=lambda: clock[0]))
    page = cast(Page, SimpleNamespace(wait_for_timeout=lambda ms: None))
    flags = iter(["row,v0", "row,v1", "row,v0,v1"])

    def read(attr, timeout):
        clock[0] += 0.09
        return next(flags)

    scan = cast(Locator, SimpleNamespace(get_attribute=read))
    assert sample(page, scan, [1, 2], 0.2) == ["mismatch", None]
    with pytest.raises(TimeoutError):
        sample(page, scan, [1, 2], 0.2)


@pytest.mark.parametrize("flags", [None, "v0,row", "v0,v0", "row,v4", "d9,row,v0", "row,v0,v1,v0"])
def test_unknown_or_corrupted_flags(flags):
    with pytest.raises(RuntimeError):
        decode(flags, [1, 2])


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    root = tmp_path_factory.mktemp("joint")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (root / "plan.json").write_text(json.dumps(plan_doc()))
    (root / "test_reward.py").write_text(r"""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["reward"])
def test_reward(ex):
    ex.goto("data:text/html,<button data-testid='issue' onclick='document.querySelector(\"article\").hidden=false'>Issue</button><article hidden data-testid='reward'><span class='state'>Ready</span><button>Use</button></article>")
    ex.click(Target("testid","issue"))
    row=Target("testid","reward")
    button=Target("css","button",within=row)
    ex.expect_together("offer",{"status":Target("css",".state",within=row),"caption":button,"available":button})
""")
    result = debug(root, "test_reward.py::test_reward")
    assert result["exit_code"] == 0, result["output_tail"]
    return load_plan(root / "plan.json"), load_run(Path(result["run_dir"]))


@pytest.mark.parametrize("damage", ["boolean", "weak", "nested"])
def test_snapshot_is_a_strict_leaf(replay, damage):
    plan, original = replay
    events = deepcopy(original)
    start, end = [e for e in events if e.get("operation", {}).get("method") == "expect_together"]
    if damage == "boolean":
        end["children"] = False
    elif damage == "weak":
        start["weakenings"] = ["fast-actionability"]
    else:
        index = next(i for i, e in enumerate(events) if e["kind"] == "assertion") + 1
        events[index:index] = [
            dict(e, step="s99", depth=1, event_id=f"nested:{i}")
            for i, e in enumerate(events)
            if e.get("operation", {}).get("method") == "click"
        ]
    assert not ui_steps(events)
    state = evaluate_attempt(events, next(e for e in events if e["kind"] == "test.end"))
    assert state["assurance"] == "unverified" and state["observed_required_assertions"] == 0
    errors = ui_plan_errors(LoadedRun.from_events(events), plan)
    assert len(errors) == len(FIELDS)
    reason = {
        "nested": "nested step inside simultaneous UI check",
        "boolean": "invalid child count for simultaneous UI check",
        "weak": "non-strict UI check",
    }[damage]
    for aid in FIELDS:
        assert any(aid in e and reason in e for e in errors)


def test_review_and_projection(replay):
    plan, events = replay
    run = LoadedRun.from_events(events)
    assert run.tests[0].assurance == "verified"
    assert not ui_plan_errors(run, plan)
    assert len({id(s) for s in ui_steps(events).values()}) == 1
    assert list(ui_steps(events)) == list(FIELDS)


@pytest.mark.parametrize("ambiguous", ["caption", "available"])
@pytest.mark.parametrize("other", ["passed", "mismatch", "ambiguous"])
def test_ambiguity_is_shared_by_every_property_of_a_button(replay, ambiguous, other):
    _, original = replay
    events = deepcopy(original)
    for event in events:
        if (
            event["kind"] == "step.end"
            and event.get("operation", {}).get("method") == "expect_together"
        ):
            event["status"] = "fail"
        if event["kind"] != "assertion" or event["assertion_id"] == "status":
            continue
        reason = "ambiguous" if event["assertion_id"] == ambiguous else other
        if reason != "passed":
            event.update(outcome="failed", actual={"error": reason})
    assert list(ui_steps(events)) == (list(FIELDS) if other == "ambiguous" else [])


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "order",
        "extra",
        "context",
        "wrong-action",
        "identity",
        "result",
        "declaration",
        "group",
        "owner",
        "dispatch",
    ],
)
def test_tampering(replay, damage):
    plan, original = replay
    events = deepcopy(original)
    run = LoadedRun.from_events(events)
    checks = [e for e in events if e["kind"] == "assertion"]
    edges = [e for e in events if e.get("operation", {}).get("method") == "expect_together"]
    actions = [e for e in events if e.get("operation", {}).get("method") == "click"]
    if damage == "missing":
        events.remove(checks[0])
    if damage == "order":
        i = events.index(checks[0])
        events[i : i + 2] = list(reversed(checks[:2]))
    if damage == "extra":
        events.insert(events.index(checks[0]), checks[0].copy())
    if damage == "context":
        for e in actions:
            e["operation"]["browser_context"] = "another"
    if damage == "wrong-action":
        actions[0]["target"] = "testid='other'"
    if damage == "identity":
        checks[0]["attempt_id"] = "another"
    if damage == "result":
        checks[0]["actual"]["matched"] = False
    if damage == "declaration":
        next(e for e in events if e["kind"] == "test.start")["assertions"][0].pop("simultaneous")
    if damage == "group":
        for e in edges:
            e["operation"]["together"] = "another"
    if damage == "owner":
        edges[0]["target"] = "testid='other'"
    if damage == "dispatch":
        edges[-1]["operation"]["dispatch"] = "not_called"
    run.events[:] = events
    assert ui_plan_errors(run, plan)
    if damage not in ("context", "wrong-action"):
        assert not ui_steps(events)
        assert evaluate_attempt(events, {"status": "passed"})["assurance"] != "verified"


@pytest.mark.parametrize("other", [True, False])
def test_action_owner_is_a_real_browser_context(observed, other):
    ex, events = observed
    main = ex.engine
    sibling = main.sibling()
    try:
        for actor in (main, sibling):
            actor.native_page().set_content('<button data-testid="issue">Issue</button>' + MARKUP)
        ex.engine = sibling if other else main
        ex.click(Target("testid", "issue"))
        ex.engine = main
        ex.expect_together("offer", FIELDS)
        plan = PlanSpec.from_dict(plan_doc())
        # Exercise the report projection with a complete attempt, keeping both
        # browser contexts and all recorded actions exactly as emitted.
        events.append({"kind": "test.end", "status": "passed"})
        for i, event in enumerate(events, 2):
            event.update(
                v="testence/2",
                run="row",
                run_id="row",
                worker="controller",
                seq=i,
                event_id=f"controller:{i}",
                project_id="audit",
                case_id="one",
                variant_id="default",
                attempt_id="attempt-controller-1",
                test="case",
                parameters={},
                proof_id="proof",
                plan_digest=plan.digest,
                policy_digest=events[0]["policy_digest"],
                test_digest="sha256:" + "b" * 64,
            )
        meta = dict(
            v="testence/2", run="row", run_id="row", worker="controller", project_id="audit"
        )
        n = len(events) + 2
        run = LoadedRun.from_events(
            [
                dict(meta, kind="run.start", event_id="controller:1", seq=1),
                *events,
                dict(meta, kind="run.end", event_id=f"controller:{n}", seq=n, status="passed"),
            ]
        )
        errors = ui_plan_errors(run, plan)
        if other:
            assert len(errors) == 3
            assert all("missing ordered UI action" in e for e in errors)
        else:
            assert errors == []
            run.events[:] = [e for e in run.events if e["kind"] != "test.end"]
            assert any("missing attempt end" in e for e in ui_plan_errors(run, plan))
    finally:
        ex.engine = main
        sibling.stop()


def test_only_the_frame_under_test_may_supply_a_match(observed):
    ex, events = observed
    page = ex.engine.native_page()
    page.set_content(MARKUP + "<iframe></iframe>")
    page.frames[1].set_content(MARKUP.replace("Ready", "Spent"))
    with ex.frame(Target("css", "iframe")), pytest.raises(StepFailed):
        ex.expect_together("offer", FIELDS, timeout_ms=180)
    assert set(ui_steps(events)) == set(FIELDS)
    assert [a["assertion_id"] for a in events if a.get("outcome") == "failed"] == ["status"]


def test_disabled_and_named_button_in_shadow_root(browser):
    doc = plan_doc()
    doc["assertions"][2]["expected"] = "disabled"
    rules = doc["x-testence-ui"]
    rules["available"]["check"] = "expect_disabled"
    named = Target("role", "button", name="Use", within=ROW)
    for k in ("caption", "available"):
        rules[k]["target"] = named.describe()
    plan = PlanSpec.from_dict(doc)
    events = [
        dict(
            kind="test.start",
            **_TestContract(plan, "plan.json", ("reward",), "one", {}).ledger_context(),
        )
    ]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    ex = Actions(browser, cast(EvidenceWriter, writer), "case", plan=plan)
    page = browser.native_page()
    page.set_content("<main></main>")
    page.evaluate(
        """html=>{document.querySelector('main').attachShadow({mode:'open'}).innerHTML=html}""",
        MARKUP.replace("<button>", "<button disabled>"),
    )
    ex.expect_together("offer", dict(FIELDS, caption=named, available=named), timeout_ms=650)
    assert set(ui_steps(events)) == set(FIELDS)


@pytest.mark.parametrize(
    "selector",
    [
        ".row:nth-child(1)",
        ".row:has(svg)",
        ".row:has(.x)",
        ".row:has(svg.x,svg.y)",
        ".row:has(svg.x):first-child",
        ".row:has(svg.x) >> nth=1",
        ".row:has(svg.x) .state",
    ],
)
def test_unsupported_row_css_fails_in_the_plan(selector):
    doc = plan_doc()
    parent = Target("css", selector)
    doc["x-testence-ui"]["status"]["target"] = Target("css", ".state", within=parent).describe()
    with pytest.raises(ContractError, match="non-positional CSS row"):
        PlanSpec.from_dict(doc)


def test_icon_selector_is_not_a_property_filter():
    doc = plan_doc()
    doc["x-testence-ui"]["status"]["target"] = Target(
        "css", ".state:has(svg.x)", within=ROW
    ).describe()
    with pytest.raises(ContractError, match="simple CSS property"):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize("damage", ["none", "hidden-copy", "wrong-icon", "label"])
def test_select_unique_row_by_icon_before_checking_fields(browser, damage):
    row = Target("css", "article:has(svg.cloud)")
    fields = {key: Target("css", target.value, within=row) for key, target in FIELDS.items()}
    doc = plan_doc()
    for key, target in fields.items():
        doc["x-testence-ui"][key]["target"] = target.describe()
    plan = PlanSpec.from_dict(doc)
    events = [
        dict(
            kind="test.start",
            **_TestContract(plan, "plan.json", ("reward",), "one", {}).ledger_context(),
        )
    ]
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    ex = Actions(browser, cast(EvidenceWriter, writer), "case", plan=plan)
    card = MARKUP.replace("<span", '<svg class="cloud"></svg><span')
    if damage == "hidden-copy":
        card += card.replace("<article ", "<article hidden ")
    if damage == "wrong-icon":
        card = card.replace("cloud", "bell")
    if damage == "label":
        card = card.replace("Ready", "Spent")
    browser.native_page().set_content(MARKUP + card)
    if damage == "none":
        ex.expect_together("offer", fields, timeout_ms=600)
        assert set(ui_steps(events)) == set(fields)
    else:
        with pytest.raises(StepFailed):
            ex.expect_together("offer", fields, timeout_ms=180)
        failed = {
            e["assertion_id"]
            for e in events
            if e["kind"] == "assertion" and e["outcome"] == "failed"
        }
        assert failed == ({"status"} if damage == "label" else set(fields))


def test_separate_assertions_cannot_replace_the_group(observed):
    ex, events = observed
    for aid, expected in (("status", "Ready"), ("caption", "Use")):
        ex.expect_text(FIELDS[aid], expected, unique=True, claim_id="reward", assertion_id=aid)
    ex.expect_enabled(BUTTON, claim_id="reward", assertion_id="available")
    assert len([e for e in events if e["kind"] == "assertion" and e["outcome"] == "passed"]) == 3
    assert not ui_steps(events)


@pytest.mark.parametrize("key", ["unique", "matched", "enabled"])
def test_integer_is_not_boolean_proof(replay, key):
    _, original = replay
    events = deepcopy(original)
    check = next(e for e in events if e.get("kind") == "assertion" and key in e["actual"])
    check["actual"][key] = 1
    assert not ui_steps(events)


@pytest.mark.parametrize(
    "method", ["POST", "DELETE", "PATCH", "PUT", None, "GET", "HEAD", "OPTIONS"]
)
def test_client_write_interrupts_the_whole_snapshot(replay, method):
    plan, original = replay
    events = deepcopy(original)
    first, *_, last = [i for i, e in enumerate(events) if e["kind"] == "assertion"]
    end = next(e for e in events if e["kind"] == "test.end")
    request = {**events[first], "kind": "api.request", "method": method, "event_id": "gw0:9999"}
    for pos in range(first, last + 2):
        data = events[:pos] + [request] + events[pos:]
        state = evaluate_attempt(data, end)
        errors = ui_plan_errors(LoadedRun.from_events(data), plan)
        if method in ("GET", "HEAD", "OPTIONS"):
            assert state["assurance"] == "verified" and not errors
            assert list(ui_steps(data)) == list(FIELDS)
        else:
            assert not ui_steps(data)
            assert state["assurance"] == "unverified"
            assert state["observed_required_assertions"] == 0
            assert state["required_assertions"] == len(FIELDS)
            assert len(errors) == len(FIELDS)
            for aid in FIELDS:
                assert any(f"{aid}: unexpected test API request" in e for e in errors)


@pytest.mark.parametrize("status", ["aborted", "skipped", "not_run"])
def test_complete_observations_do_not_cover_an_interrupted_scenario(replay, status):
    plan, original = replay
    events = deepcopy(original)
    run = LoadedRun.from_events(events)
    assert not ui_plan_errors(run, plan)
    end = next(e for e in run.events if e["kind"] == "test.end")
    end["status"] = status
    assert evaluate_attempt(run.events, end)["assurance"] == "inconclusive"
    assert any(f"ended as {status}" in e for e in ui_plan_errors(run, plan))
