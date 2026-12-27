"""A successful exact UI check and its private diagnostic can share one sample."""

import json
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import pytest

from testence.assurance import ui_steps
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine._fingerprint import field_sample
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from tests.test_state_budget import setup_clock

FIELD = Target("css", "#days")
PRIVATE = "synthetic-private-choice"
BIND = {"claim_id": "retention", "assertion_id": "days"}
FP: dict[str, Any] = dict(
    tag="input", role="textbox", text="", classes=[], id="days", ariaLabel=None, testid=None
)


def actions(engine, policy="every-green"):
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    return Actions(engine, cast(EvidenceWriter, writer), "case", fingerprints=policy), events


@pytest.mark.parametrize("initial", ["different", "missing", "hidden", "hidden frame"])
def test_only_the_successful_poll_supplies_the_sample(monkeypatch, initial):
    engine, _, locator, page, _ = setup_clock(monkeypatch, limit=500)
    locator.evaluate_all.side_effect = [initial, ["matched", FP]]
    ex, events = actions(engine)
    ex.expect_value(FIELD, PRIVATE, **BIND)
    assert locator.evaluate_all.call_count == 2
    assert all(
        c.args == (engine._VISIBLE_VALUE_SAMPLE, PRIVATE)
        for c in locator.evaluate_all.call_args_list
    )
    page.wait_for_timeout.assert_called_once()
    assert events[-1]["fingerprint"] == FP
    assert "fingerprint_read_us" not in events[-1]
    assert events[-1]["fingerprint_source"] == "visible_value"
    assert ui_steps(events)["days"] is events[0]
    assert events[1]["outcome"] == "passed"
    assert PRIVATE not in json.dumps([events, engine.wait_ledger()])
    assert field_sample.get() is None


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (None, "empty"),
        (False, "error"),
        (True, "invalid"),
        ({}, "invalid"),
        ({**FP, "text": PRIVATE}, "invalid"),
        ({**FP, "tag": "div"}, "invalid"),
        ({**FP, "value": PRIVATE}, "invalid"),
    ],
)
def test_bad_fingerprint_cannot_cause_a_second_lookup(monkeypatch, payload, reason):
    engine, _, locator, _, _ = setup_clock(monkeypatch)
    locator.evaluate_all.return_value = ["matched", payload]
    ex, events = actions(engine)
    ex.expect_value(FIELD, PRIVATE, **BIND)
    assert events[1]["outcome"] == "passed"
    assert events[-1]["fingerprint_status"] == reason
    assert events[-1]["fingerprint_source"] == "visible_value"
    assert not events[-1]["fingerprint"]
    assert PRIVATE not in json.dumps(events)
    locator.evaluate_all.assert_called_once()


@pytest.mark.parametrize(
    ("reply", "outcome"),
    [
        ("ambiguous", "failed"),
        ("unsupported", "failed"),
        ("unknown frame", "inconclusive"),
        (["different", FP], "inconclusive"),
        (["matched"], "inconclusive"),
        ("matched", "inconclusive"),
        ({"value": PRIVATE}, "inconclusive"),
    ],
)
def test_unconfirmed_reply_is_never_an_observation(monkeypatch, reply, outcome):
    engine, _, locator, _, _ = setup_clock(monkeypatch)
    locator.evaluate_all.return_value = reply
    ex, events = actions(engine)
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, PRIVATE, **BIND)
    assert events[1]["outcome"] == outcome
    assert events[-1]["status"] == "fail"
    assert PRIVATE not in json.dumps(events)
    assert field_sample.get() is None
    locator.evaluate_all.assert_called_once()


def test_late_sample_does_not_escape_to_the_next_step(monkeypatch):
    engine, clock, locator, _, _ = setup_clock(monkeypatch, limit=250)

    def delayed(*_):
        clock.now += 251
        return ["matched", {**FP, "id": "late"}]

    locator.evaluate_all.side_effect = delayed
    ex, events = actions(engine)
    with pytest.raises(StepFailed):
        ex.expect_value(FIELD, PRIVATE, **BIND)
    assert events[1]["outcome"] == "failed"
    assert field_sample.get() is None
    locator.evaluate_all.side_effect = None
    locator.evaluate_all.return_value = ["matched", FP]
    ex.expect_value(FIELD, PRIVATE, claim_id="retention", assertion_id="next")
    assert events[-1]["fingerprint"] == FP
    assert locator.evaluate_all.call_count == 2


@pytest.mark.parametrize("mode", ["once", "tracing", "custom"])
def test_policies_and_adapter_overrides_keep_their_own_read(monkeypatch, mode):
    engine, _, locator, _, _ = setup_clock(monkeypatch)
    engine._tracing = mode == "tracing"
    reader = Mock(return_value=FP)
    if mode == "custom":
        monkeypatch.setattr(engine, "element_fingerprint", reader)
    locator.evaluate_all.side_effect = ["matched", FP]
    ex, events = actions(engine, "once" if mode == "once" else "every-green")
    ex.expect_value(FIELD, PRIVATE, **BIND)
    assert locator.evaluate_all.call_args_list[0].args == (engine._VISIBLE_VALUE, PRIVATE)
    if mode == "custom":
        reader.assert_called_once_with(FIELD)
    else:
        assert locator.evaluate_all.call_args_list[1].args == (engine._PRIVATE_FIRST_FINGERPRINT,)
    assert events[-1]["fingerprint"] == FP
    assert "fingerprint_read_us" in events[-1]
    assert "fingerprint_source" not in events[-1]


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize(
    ("markup", "role"),
    [
        ('<input type="password" value="synthetic-private-choice">', None),
        ("<textarea>synthetic-private-choice</textarea>", "textbox"),
        (
            '<select><option value="synthetic-private-choice">private-label</option></select>',
            "combobox",
        ),
        (
            '<input list="options" value="synthetic-private-choice"><datalist id="options"></datalist>',
            "combobox",
        ),
    ],
)
def test_real_field_is_read_once_without_instance_getters(browser, markup, role):
    page = browser.native_page()
    page.set_content(markup.replace(">", ' id="days" class="selected" aria-label="Days">', 1))
    page.evaluate("""() => {
        window.reads=0;
        const el=document.querySelector("#days");
        for (const key of ["textContent","value","getAttribute","classList","id","type","list"])
            Object.defineProperty(el,key,{get(){window.reads++;throw new Error("instance read");}});
    }""")
    ex, events = actions(browser)
    ex.expect_value(FIELD, PRIVATE, **BIND)
    fp = events[-1]["fingerprint"]
    assert fp["id"] == "days" and fp["classes"] == ["selected"]
    assert fp["role"] == role and fp["ariaLabel"] == "Days" and fp["text"] == ""
    assert page.evaluate("window.reads") == 0
    assert PRIVATE not in json.dumps(events) and "private-label" not in json.dumps(events)
    assert "fingerprint_read_us" not in events[-1]
    assert ui_steps(events)["days"] is events[0]


def test_replacement_after_success_does_not_supply_the_diagnostic(browser):
    page = browser.native_page()
    page.set_content('<input id="days" value="synthetic-private-choice" class="original">')
    events = []

    def emit(kind, **data):
        events.append({"kind": kind, **data})
        if kind == "assertion":
            page.evaluate("""() => {
                const replacement = document.createElement('input');
                replacement.id='days';
                replacement.className='after';
                document.getElementById('days').replaceWith(replacement);
            }""")

    ex = Actions(browser, cast(EvidenceWriter, SimpleNamespace(emit=emit)), "case")
    ex.expect_value(FIELD, PRIVATE, **BIND)
    assert page.locator("#days").input_value() == ""
    assert events[-1]["fingerprint"]["classes"] == ["original"]
    assert ui_steps(events)["days"] is events[0]
