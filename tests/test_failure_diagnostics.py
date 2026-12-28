"""A failed step says what the page held, and evidence is recorded once.

Launch-hardening audit, 26 September 2026 (A1-04, A1-07, A1-08, A1-09). A timeout
alone tells a reader how long something was waited for; the next question is what
the target matched instead — nothing, several elements, or one showing other text.
"""

from __future__ import annotations

import time
import urllib.parse

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine, _under
from testence.evidence import EvidenceWriter

PAGE = "data:text/html," + urllib.parse.quote(
    """<!doctype html>
<p id=count>0 items left</p>
<ul><li>alpha</li><li>beta</li><li>gamma</li><li>delta</li></ul>
<label>Show <select><option>All</option><option>Done</option></select></label>
"""
)

COUNT = Target("css", "#count")
ITEMS = Target("css", "li")
FILTER_BY_LABEL = Target("label", "Show")


@pytest.fixture
def ex(tmp_path):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    writer = EvidenceWriter(tmp_path, worker="")
    try:
        engine.start()
        engine.goto(PAGE)
        engine.timeout_ms = 500
        yield Actions(engine, writer, "test_failure_diagnostics.py::case")
    finally:
        writer.close()
        engine.stop()


def _failed(call) -> StepFailed:
    with pytest.raises(StepFailed) as caught:
        call()
    return caught.value


def test_a_wrong_text_names_the_text_that_is_there(ex):
    failure = _failed(lambda: ex.expect_text(COUNT, "5 items left"))

    assert "1 element matches, showing '0 items left'" in str(failure)
    assert str(failure).index("showing") < str(failure).index("AssertionError")


def test_transparent_confirmation_cannot_be_reported_as_showing(ex):
    page = ex.engine.native_page()
    page.set_content('<output data-testid="message" style="opacity:0">Saved</output>')
    target = Target("testid", "message")
    failure = _failed(lambda: ex.expect_text(target, "Saved"))
    hint = "1 element matches, no visible box"
    assert hint in str(failure) and "showing" not in str(failure)
    ex.writer.close()
    ledger = (ex.writer.run_dir / "run.jsonl").read_text(encoding="utf-8")
    assert hint in ledger and "showing 'Saved'" not in ledger


def test_preview_preserves_hidden_positions_and_reads_replacements_afresh(ex):
    page = ex.engine.native_page()
    page.set_content("""
        <section style="opacity:0"><output>Transparent</output></section>
        <output>Pending</output><output hidden>Hidden</output>
        <output style="visibility:hidden">Fourth</output>""")
    target = Target("css", "output")
    summary = ex.engine.describe_matches(target)
    assert (
        "4 elements match (nth=0: no visible box, nth=1: 'Pending', nth=2: no visible box, ...)"
        in summary
    )
    assert "Transparent" not in summary and "Hidden" not in summary
    page.set_content('<output><span style="opacity:0">Saved</span></output>')
    assert ex.engine.describe_matches(target) == "1 element matches, innerText 'Saved'"
    page.set_content('<output style="display:block;transform:scale(0)">Saved</output>')
    assert ex.engine.describe_matches(target) == "1 element matches, no visible box"
    page.set_content("<output>Updated</output>")
    assert ex.engine.describe_matches(target) == "1 element matches, showing 'Updated'"


def test_preview_checks_the_frame_and_ignores_page_visibility_overrides(ex):
    page = ex.engine.native_page()
    page.set_content('<iframe style="opacity:0" srcdoc="<output>Saved</output>"></iframe>')
    frame = page.frames[1]
    frame.locator("output").wait_for()
    frame.evaluate("() => {Element.prototype.checkVisibility=()=>true}")
    with ex.engine.frame(Target("css", "iframe")):
        target = Target("css", "output")
        assert ex.engine.describe_matches(target) == "1 element matches, no visible box"
        page.locator("iframe").evaluate("el=>el.style.opacity=1")
        frame.locator("output").evaluate("el=>el.style.visibility='hidden'")
        assert ex.engine.describe_matches(target) == "1 element matches, no visible box"
        frame.locator("output").evaluate("el=>el.style.visibility='visible'")
        assert ex.engine.describe_matches(target) == "1 element matches, showing 'Saved'"


def test_an_ambiguous_target_says_how_many_matched(ex):
    failure = _failed(lambda: ex.click(ITEMS))

    assert "4 elements match (nth=0: 'alpha', nth=1: 'beta', nth=2: 'gamma', ...)" in str(failure)
    assert "nth=" in str(failure)
    assert "within=Target" in str(failure)


def test_a_missing_target_points_at_the_same_name_in_the_accessibility_tree(ex):
    failure = _failed(lambda: ex.select(FILTER_BY_LABEL, label="Done"))

    assert "no element matches" in str(failure)
    assert """combobox "Show" (Target('role', 'combobox', name='Show'))""" in str(failure)
    assert "no element matches label='Show'" in str(failure)


def test_the_ledger_step_carries_the_same_account(ex, tmp_path):
    _failed(lambda: ex.expect_text(COUNT, "5 items left"))
    ex.writer.close()

    ledger = next(tmp_path.glob("*/run.jsonl")).read_text(encoding="utf-8")
    assert "showing '0 items left'" in ledger


def test_switching_back_to_a_tab_does_not_record_its_events_twice(ex):
    engine = ex.engine
    engine._context.new_page()
    for index in (1, 0, 1, 0, 1, 0):
        engine.switch_page(index)
    engine._require_page().evaluate("console.error('marker-once')")
    # Wait for the event instead of a fixed pause, then give a duplicate time to land.
    deadline = time.monotonic() + 5
    while not any("marker-once" in entry["text"] for entry in engine.console_log()):
        assert time.monotonic() < deadline, "the console event never arrived"
        engine._require_page().wait_for_timeout(50)
    engine._require_page().wait_for_timeout(300)

    messages = [entry for entry in engine.console_log() if "marker-once" in entry["text"]]
    assert len(messages) == 1


def test_waiting_for_at_least_zero_elements_does_not_wait(ex):
    assert ex.engine.wait_for_count(Target("css", ".absent"), minimum=0, timeout_ms=5_000) == 0


def test_a_default_browser_starts_while_another_run_holds_9222():
    """A fixed default port made a second run's browser fail to start its devtools
    server and hang in launch (seen under a parallel suite on 26 September 2026)."""
    import socket
    from urllib.parse import urlsplit

    from testence.config import Settings

    assert Settings().debug_port == 0
    holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        holder.bind(("127.0.0.1", 9222))
        holder.listen()
    except OSError:
        pass  # something else already holds it, which is the situation under test
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        engine.goto(PAGE)
        endpoint = engine.browser_manifest()["cdp_endpoint"]
        # The devtools server is listening where the pack says it is.
        socket.create_connection(("127.0.0.1", urlsplit(endpoint).port), timeout=5).close()
    finally:
        engine.stop()
        holder.close()
    assert not endpoint.endswith((":9222", ":0"))


@pytest.mark.parametrize(
    ("url", "base", "under"),
    [
        ("http://localhost:3000/todos", "http://localhost:3000", True),
        ("http://localhost:3000", "http://localhost:3000", True),
        ("http://localhost:3000?q=1", "http://localhost:3000", True),
        ("http://localhost:30001/todos", "http://localhost:3000", False),
        ("http://localhost:3000.evil.test/", "http://localhost:3000", False),
        ("https://host/app/x", "https://host/app", True),
        ("https://host/apple", "https://host/app", False),
        ("https://host/app/x", "https://host/app/", True),
        ("http://host/app/x", "https://host/app", False),
    ],
)
def test_client_side_navigation_stays_on_the_configured_origin(url, base, under):
    assert _under(url, base) is under


def test_a_missing_visual_baseline_is_missing_evidence_not_an_os_error(tmp_path):
    from testence.visual import VisualUnavailable, _bytes

    with pytest.raises(VisualUnavailable, match="no reviewed visual baseline"):
        _bytes(tmp_path / "never-recorded" / "baseline.json")


@pytest.mark.parametrize(
    ("line", "role", "name"),
    [
        ('combobox "Say \\"hi\\" now"', "combobox", 'Say "hi" now'),
        ('graphics-symbol "Logo"', "graphics-symbol", "Logo"),
        (r'button "C:\\temp" [disabled]', "button", r"C:\temp"),
    ],
)
def test_a_hint_names_the_element_as_its_target_would(line, role, name):
    from testence.engine.playwright_cdp import _ARIA_ENTRY, _ARIA_ESCAPE

    matched = _ARIA_ENTRY.match(line)
    assert matched is not None
    assert (matched.group(1), _ARIA_ESCAPE.sub(r"\1", matched.group(2))) == (role, name)


def test_match_summary_uses_one_isolated_read_in_the_active_frame(ex, monkeypatch):
    from playwright.sync_api import Locator

    engine = ex.engine
    page = engine.native_page()
    page.set_content(
        '<button>Outer</button><iframe srcdoc="<button>One</button><button>Two</button>"></iframe>'
    )
    frame = page.frames[1]
    frame.locator("button").first.wait_for()
    frame.evaluate("""() => Object.defineProperty(HTMLElement.prototype, "innerText",
        {get: () => "page override"}) && true""")
    reads = []
    original = Locator.input_value

    def read(self, *args, **kwargs):
        reads.append((args, kwargs))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Locator, "input_value", read)
    target = Target("role", "button")
    with engine.frame(Target("css", "iframe")):
        reads.clear()
        assert "2 elements match (nth=0: 'One', nth=1: 'Two')" in engine.describe_matches(target)
        assert reads == [((), {"timeout": 500})]
        frame.set_content("<button>New</button>")
        assert engine.describe_matches(target) == "1 element matches, showing 'New'"
    assert engine.describe_matches(target) == "1 element matches, showing 'Outer'"


def test_interrupted_hint_cannot_hide_a_duplicate(monkeypatch, ex):
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    from testence.engine import outcome_snapshot

    def interrupted(*args):
        raise PlaywrightTimeoutError("private diagnostic")

    monkeypatch.setattr(outcome_snapshot, "describe", interrupted)
    with pytest.raises(
        AssertionError, match="outcome 'items' is ambiguous: match details unavailable"
    ):
        ex.engine.visible_outcomes({"items": ITEMS})
