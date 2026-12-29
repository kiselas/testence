"""The grouped selector must encode the exact same live observations."""

import json
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error

from testence.engine import Target, outcome_snapshot, playwright_wait, row
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import ScanArm, scan_arms, text_candidate, visible_only
from testence.engine.protocol import RowCheck
from testence.engine.rendered_text import text_collection


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def page(browser):
    return browser.native_page()


@pytest.mark.parametrize("exact", [True, False])
@pytest.mark.parametrize(
    "value", ['a"b', "Кнопка 🍲", "a >> nth=1", "line\nbreak", r"a\b", "Ω\u2028x"]
)
def test_collection_keeps_both_json_layers(page, exact, value):
    target = Target("css", "section output")
    loc = text_candidate(page.locator(target.value), value, exact=exact)
    mode = "x" if exact else "s"
    finish = f"testence_rendered=f{mode}" + json.dumps(value, ensure_ascii=False)
    native = (
        page.locator("testence_rendered=start")
        .or_(loc.locator("testence_rendered=add"))
        .or_(page.locator(finish))
    )
    combined = text_collection(page, target, loc, value, exact)
    assert combined is not None
    assert combined._impl_obj._selector == native._impl_obj._selector


@pytest.mark.parametrize("mode", ["native", "other", "frame", "no-filter"])
@pytest.mark.parametrize("count", [1, 2, 12])
def test_ordered_outcomes_keep_native_duplicate_then_visible_arms(page, monkeypatch, mode, count):
    if mode == "other":
        monkeypatch.setattr(playwright_wait, "_driver_version", "1.61.0")
    if mode == "no-filter":
        monkeypatch.setattr(playwright_wait, "_VISIBLE_FILTER", False)
    scope = page.frame_locator("iframe") if mode == "frame" else page
    locators = [scope.get_by_role("button", name=f'ОК >> "{i}"', exact=True) for i in range(count)]
    native = scope.locator("testence_scan=start")
    for i, loc in enumerate(locators):
        native = native.or_(loc.nth(1).locator(f"testence_scan=d{i}"))
        native = native.or_(visible_only(loc).first.locator(f"testence_scan=v{i}"))
    actual = outcome_snapshot._arms(scope, locators)
    assert actual._impl_obj._selector == native._impl_obj._selector


@pytest.mark.parametrize("kind", ["row", "collection"])
def test_foreign_page_keeps_frame_error_even_after_valid_first_arm(page, kind):
    other = page.context.new_page()
    try:
        foreign = other.locator("output")
        with pytest.raises(Error, match="same frame"):
            if kind == "row":
                scan_arms(
                    page,
                    [
                        ScanArm(page.locator("section"), "first", "row"),
                        ScanArm(foreign, "visible", "v0"),
                    ],
                )
            else:
                text_collection(page, Target("css", "output"), foreign, "OK", True)
    finally:
        other.close()


@pytest.mark.parametrize("kind", ["row", "collection"])
def test_no_native_replay_after_failure(page, monkeypatch, kind):
    loc = page.locator("button")
    build = Mock(side_effect=RuntimeError("cannot compose"))
    monkeypatch.setattr(page, "locator", build)
    with pytest.raises(RuntimeError, match="cannot compose"):
        if kind == "row":
            scan_arms(page, [ScanArm(loc, "visible", "row")])
        else:
            text_collection(page, Target("css", "button"), loc, "OK", True)
    build.assert_called_once()


def test_hidden_duplicates_and_replacement_are_observed_together(page):
    page.set_content("<section><output>OK</output><button disabled>Save</button></section>")
    root = Target("css", "section")
    state, button = [Target("css", tag, within=root) for tag in ("output", "button")]
    parent = page.locator("section")
    children = {t: parent.locator(t.value) for t in (state, button)}
    checks = [
        RowCheck("state", "claim", "expect_text", state, "OK"),
        RowCheck("label", "claim", "expect_text", button, "Save"),
        RowCheck("enabled", "claim", "expect_enabled", button, None),
    ]
    scan = row.build_scan(page, parent, children, checks)

    def read():
        return row.decode(scan.get_attribute("data-scan", timeout=1500), [1, 2, 2])

    assert read() == [None, None, "mismatch"]
    parent.evaluate("el=>el.innerHTML='<output>Wait</output><button>Save</button>'")
    assert read() == ["mismatch", None, None]
    parent.evaluate(
        "el=>el.innerHTML='<output>OK</output><button>Save</button><button hidden>Other</button>'"
    )
    assert read() == [None, "ambiguous", "ambiguous"]
    parent.evaluate("el=>el.innerHTML='<output>OK</output><button>Save</button>'")
    assert read() == [None, None, None]


@pytest.mark.parametrize("signal", [False, True])
def test_outcome_duplicates_and_conflicts_survive_the_join(browser, page, signal):
    page.set_content("<output>Done</output><output hidden>Second</output><aside>Error</aside>")
    outcomes = {"ok": Target("css", "output"), "error": Target("css", "aside")}
    query = outcome_snapshot.prepare(page, outcomes, browser._locate, signal=signal)
    assert outcome_snapshot.snapshot(query, 1500, None) == ([0, 1], 0)
    if signal:
        assert query.signal is not None
        wake = outcome_snapshot.Wake(query.signal)
        wake.read(1500)
        with pytest.raises(AssertionError, match="ambiguous"):
            wake.check(list(outcomes))
    page.locator("output[hidden]").evaluate("el=>el.remove()")
    assert outcome_snapshot.snapshot(query, 1500, None) == ([0, 1], None)
    if signal:
        wake.read(1500)
        with pytest.raises(AssertionError, match="conflicting"):
            wake.check(list(outcomes))
    page.locator("aside").evaluate("el=>el.remove()")
    assert outcome_snapshot.snapshot(query, 1500, None) == ([0], None)
