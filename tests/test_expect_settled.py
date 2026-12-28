"""``ex.expect_settled``: measure an element after it has stopped moving.

A drawer that slides in is visible from its first frame, so a width read right after
``expect_visible`` is a width of the transition, not of the drawer: the measurement
flaked between runs. ``expect_settled`` waits until the box is the same two animation
frames running and lies wholly inside the viewport.
"""

from __future__ import annotations

import json
import urllib.parse

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, UnsupportedCapability
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

#: Final width of the drawer; the transition takes long enough that an unsettled read
#: lands in the middle of it on any runner.
WIDTH = 320

PAGE = "data:text/html," + urllib.parse.quote(
    f"""<!doctype html>
<style>
  body {{ margin: 0; }}
  #drawer {{ position: fixed; top: 0; right: 0; height: 200px; width: 0;
            background: #456; overflow: hidden; transition: width 900ms linear; }}
  #drawer.open {{ width: {WIDTH}px; }}
  #runaway {{ position: fixed; top: 0; left: 0; width: 40px; height: 40px;
             background: #a33; animation: spin 400ms linear infinite; }}
  @keyframes spin {{ from {{ left: 0; }} to {{ left: 300px; }} }}
  #below {{ position: absolute; top: 4000px; width: 40px; height: 40px; background: #3a3; }}
</style>
<button id=open onclick="document.getElementById('drawer').classList.add('open')">Open</button>
<div id=drawer>Drawer</div>
<div id=runaway></div>
<div id=below>Below</div>
"""
)

OPEN = Target("css", "#open")
DRAWER = Target("css", "#drawer")
RUNAWAY = Target("css", "#runaway")
BELOW = Target("css", "#below")


@pytest.fixture(scope="module")
def browser():
    owned = PlaywrightCdpEngine(headed=False)
    try:
        owned.start()
        yield owned
    finally:
        owned.stop()


@pytest.fixture
def engine(browser):
    browser.goto(PAGE)  # a fresh document: the drawer closed, no animation running
    browser.reset_taps()
    return browser


@pytest.fixture
def ex(engine, tmp_path):
    writer = EvidenceWriter(tmp_path)
    try:
        yield Actions(engine, writer, "test_expect_settled.py::case")
    finally:
        writer.close()


def _width(engine) -> float:
    return float(engine.eval_js("document.getElementById('drawer').getBoundingClientRect().width"))


def test_without_settling_the_width_is_a_width_of_the_transition(ex, engine):
    ex.click(OPEN)
    ex.expect_visible(DRAWER)
    assert _width(engine) != WIDTH


def test_settled_width_is_the_width_the_drawer_keeps(ex, engine):
    ex.click(OPEN)
    ex.expect_settled(DRAWER, "the drawer has finished sliding in")
    assert _width(engine) == WIDTH


def test_settling_is_a_recorded_step_and_a_ledger_wait(ex, engine):
    ex.click(OPEN)
    ex.expect_settled(DRAWER)
    waits = [entry for entry in engine.wait_ledger() if entry["op"] == "expect_settled"]
    assert len(waits) == 1 and waits[0]["ok"] and waits[0]["ms"] >= 500
    events = [json.loads(line) for line in ex.writer.path.read_text("utf-8").splitlines()]
    (start,) = [e for e in events if e["kind"] == "step.start" and "settled" in e["intent"]]
    assert start["intent"] == "expect css='#drawer' settled"


def test_an_element_that_never_stops_fails_as_an_assertion(ex):
    with pytest.raises(StepFailed) as caught:
        ex.expect_settled(RUNAWAY, timeout_ms=1_500)
    assert isinstance(caught.value.cause, AssertionError)
    assert "still moving" in str(caught.value.cause)


def test_an_element_outside_the_viewport_is_not_settled(ex):
    with pytest.raises(StepFailed) as caught:
        ex.expect_settled(BELOW, timeout_ms=400)
    assert "not wholly inside the viewport" in str(caught.value.cause)


def test_an_engine_without_the_dom_capability_refuses(tmp_path):
    class _NoDom:
        def capabilities(self):
            return frozenset({"lifecycle"})

    writer = EvidenceWriter(tmp_path)
    try:
        actions = Actions(_NoDom(), writer, "t::case")  # type: ignore[arg-type]
        with pytest.raises(UnsupportedCapability, match="browser.dom"):
            actions.expect_settled(DRAWER)
    finally:
        writer.close()


@pytest.mark.parametrize(
    ("located", "visible", "received", "success"),
    [
        (125, 375, 500, True),
        (125, 375, 501, False),
        (125, 500, None, False),
        (500, None, None, False),
    ],
)
def test_settled_shares_one_deadline(monkeypatch, located, visible, received, success):
    from types import SimpleNamespace

    from testence.engine import playwright_cdp

    engine = PlaywrightCdpEngine()
    clock = SimpleNamespace(now=0)
    calls = []

    def locate(target):
        clock.now = located
        return SimpleNamespace(wait_for=wait, element_handle=resolve)

    def wait(*, state, timeout):
        calls.append((state, timeout))
        assert visible is not None
        clock.now = visible

    def resolve(*, timeout):
        calls.append(("resolve", timeout))
        return SimpleNamespace(evaluate=evaluate, dispose=lambda: calls.append(("dispose",)))

    def evaluate(script, remaining):
        calls.append(("measure", remaining))
        assert received is not None
        clock.now = received
        return {"ok": True, "frames": 2}

    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    monkeypatch.setattr(engine, "_locate", locate)
    if success:
        engine.expect_settled(OPEN, 500)
    else:
        with pytest.raises(AssertionError, match="did not settle"):
            engine.expect_settled(OPEN, 500)
    assert engine.wait_ledger()[-1]["ok"] is success
    expected = []
    if visible is not None:
        expected.append(("visible", 375))
    if received is not None:
        expected.extend([("resolve", 125), ("measure", 125), ("dispose",)])
    assert calls == expected


@pytest.mark.parametrize(
    "reply",
    [
        {"ok": 1, "frames": 2},
        {"ok": True, "frames": True},
        {"ok": True, "frames": 1},
        {"ok": True},
        None,
    ],
)
def test_settled_requires_two_confirmed_frames(monkeypatch, reply):
    from types import SimpleNamespace

    engine = PlaywrightCdpEngine()
    handle = SimpleNamespace(evaluate=lambda *a: reply, dispose=lambda: None)
    locator = SimpleNamespace(wait_for=lambda **kw: None, element_handle=lambda **kw: handle)
    monkeypatch.setattr(engine, "_locate", lambda target: locator)
    with pytest.raises(AssertionError, match="did not settle"):
        engine.expect_settled(OPEN, 250)
    assert engine.wait_ledger()[-1]["ok"] is False


def test_settled_releases_success_timer(engine):
    page = engine.native_page()
    page.evaluate("""() => {
        const start = window.setTimeout.bind(window);
        const cancel = window.clearTimeout.bind(window);
        const pending = new Set();
        window.timerAudit = {started: 0, pending};
        window.setTimeout = (...args) => {
            const id = start(...args);
            window.timerAudit.started++;
            pending.add(id);
            return id;
        };
        window.clearTimeout = id => {
            pending.delete(id);
            cancel(id);
        };
    }""")
    engine.expect_settled(OPEN, 1500)
    assert page.evaluate("[timerAudit.started, timerAudit.pending.size]") == [1, 0]
