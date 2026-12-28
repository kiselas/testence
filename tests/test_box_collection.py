"""A geometry reader must not splice different lists together by index."""

from contextlib import nullcontext
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock, call

import pytest
from playwright.sync_api import ElementHandle, Locator

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Box, Engine, Target
from testence.engine.playwright_cdp import _SAME_BOX_TARGETS, PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.profiling import summarize
from testence.timing_waits import WaitOutcomes, wait_row

ITEMS = Target("css", ".item")
RECT = {"x": 4, "y": 2, "width": 10, "height": 20}


def prepared(monkeypatch, n=3):
    engine = PlaywrightCdpEngine(timeout_ms=750)
    locator = Mock(spec=Locator)
    handles = [Mock(spec=ElementHandle) for _ in range(n)]
    for i, handle in enumerate(handles):
        handle.bounding_box.return_value = None if i == 1 else dict(RECT, x=i * 10)
    locator.element_handles.return_value = handles
    locator.evaluate_all.return_value = True
    monkeypatch.setattr(engine, "_locate", lambda target: locator)
    return engine, locator, handles


@pytest.mark.parametrize("minimum", [0, 1, 3])
def test_one_list_and_native_boxes_include_hidden_matches_in_minimum(monkeypatch, minimum):
    engine, locator, handles = prepared(monkeypatch)
    assert engine.bounding_boxes_at_least(ITEMS, minimum) == [dict(RECT, x=0), dict(RECT, x=20)]
    assert locator.nth.call_args_list == ([call(minimum - 1)] if minimum else [])
    if minimum:
        locator.nth.return_value.wait_for.assert_called_once_with(state="attached", timeout=750)
    locator.count.assert_not_called()
    locator.element_handles.assert_called_once_with()
    locator.evaluate_all.assert_called_once_with(_SAME_BOX_TARGETS, handles)
    for handle in handles:
        handle.bounding_box.assert_called_once_with()
        handle.dispose.assert_called_once_with()
    assert engine._waits[-1]["op"] == "boxes" and engine._waits[-1]["ok"] is True


def test_empty_immediate_read_never_waits(monkeypatch):
    engine, locator, _ = prepared(monkeypatch, n=0)
    assert engine.bounding_boxes(ITEMS) == []
    locator.nth.assert_not_called()
    locator.evaluate_all.assert_not_called()


@pytest.mark.parametrize("result", [False, None, 1, "true", {}])
def test_identity_confirmation_requires_true_and_releases_all(monkeypatch, result):
    engine, locator, handles = prepared(monkeypatch)
    locator.evaluate_all.return_value = result
    with pytest.raises(AssertionError, match="changed"):
        engine.bounding_boxes(ITEMS)
    assert engine._waits[-1]["ok"] is False
    locator.element_handles.assert_called_once_with()
    for handle in handles:
        handle.dispose.assert_called_once_with()


@pytest.mark.parametrize("stage", ["first", "middle", "last", "confirm", "dispose"])
def test_failed_measurement_does_not_leak_or_retry(monkeypatch, stage):
    engine, locator, handles = prepared(monkeypatch)
    failure = RuntimeError("transport")
    if stage == "confirm":
        locator.evaluate_all.side_effect = failure
    elif stage == "dispose":
        handles[1].dispose.side_effect = failure
    else:
        handles[["first", "middle", "last"].index(stage)].bounding_box.side_effect = failure
    with pytest.raises(RuntimeError, match="transport"):
        engine.bounding_boxes_at_least(ITEMS, 2)
    assert engine._waits[-1]["ok"] is False
    locator.element_handles.assert_called_once_with()
    for handle in handles:
        assert handle.bounding_box.call_count <= 1
        handle.dispose.assert_called_once_with()


def test_shrink_after_wait_fails_before_measurement(monkeypatch):
    engine, locator, handles = prepared(monkeypatch, n=1)
    with pytest.raises(AssertionError, match="expected at least 2 elements, read 1"):
        engine.bounding_boxes_at_least(ITEMS, 2)
    handles[0].bounding_box.assert_not_called()
    handles[0].dispose.assert_called_once_with()
    locator.evaluate_all.assert_not_called()
    assert engine._waits[-1]["ok"] is False


@pytest.mark.parametrize("actual", [0, 1, 2, 4])
def test_count_rechecks_after_wait(monkeypatch, actual):
    engine, locator, _ = prepared(monkeypatch)
    locator.count.return_value = actual
    if actual < 2:
        with pytest.raises(AssertionError, match="expected at least 2"):
            engine.wait_for_count(ITEMS, 2, timeout_ms=123)
    else:
        assert engine.wait_for_count(ITEMS, 2, timeout_ms=123) == actual
    locator.nth.assert_called_once_with(1)
    locator.nth.return_value.wait_for.assert_called_once_with(state="attached", timeout=123)
    locator.count.assert_called_once_with()


@pytest.mark.parametrize("minimum", [0, 2])
def test_existing_adapters_keep_their_reader(minimum):
    legacy = SimpleNamespace(
        wait_for_count=Mock(return_value=2),
        bounding_boxes=Mock(return_value=[RECT]),
        capabilities=lambda: frozenset({"browser.dom"}),
        element_fingerprint=lambda _: {},
    )
    writer = Mock(spec=EvidenceWriter)
    actions = Actions(cast(Engine, legacy), writer, "case")
    assert actions.boxes(ITEMS, minimum=minimum) == [Box.of(RECT)]
    assert legacy.wait_for_count.call_args_list == ([call(ITEMS, minimum)] if minimum else [])
    legacy.bounding_boxes.assert_called_once_with(ITEMS)
    assert writer.emit.call_args.kwargs["read"] == {"items": 1}


def test_geometry_has_a_separate_budget_without_selector_text():
    event = {
        "kind": "test.waits",
        "test": "case",
        "ops": 2,
        "waited_ms": 22,
        "by_op": {"boxes": {"n": 1, "ms": 15}, "private-selector": {"n": 1, "ms": 7}},
    }
    waits = WaitOutcomes()
    waits.observe(event)
    row = wait_row([waits], complete=True)
    assert row and set(row["by_op"]) == {"boxes", "other"}
    assert row["by_op"]["boxes"]["unknown"] == {"n": 1, "ms": 15}
    profile = summarize([event])
    assert [op["op"] for op in profile["operations"]] == ["boxes"]
    assert "private-selector" not in repr(profile)


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("scope", ["document", "frame", "shadow"])
@pytest.mark.parametrize("change", ["stable", "remove", "insert", "replace", "move", "unmatch"])
def test_real_nodes_survive_until_the_last_measurement(
    browser, tmp_path, monkeypatch, scope, change
):
    page = browser.native_page()
    markup = """<div class=item style="margin:3px;transform:rotate(5deg);height:12px">A</div>
    <div class=item hidden>B</div><div class=item style="width:39px;height:7px">C</div>"""
    if scope == "frame":
        page.set_content(f"""<iframe style="margin:44px" srcdoc='{markup}'></iframe>""")
    elif scope == "shadow":
        page.set_content("<section></section>")
        page.locator("section").evaluate(
            "(e, html) => e.attachShadow({mode:'open'}).innerHTML=html", markup
        )
    else:
        page.set_content(markup)
    mutations = {
        "remove": "e => e.remove()",
        "insert": "e => e.after(e.cloneNode(true))",
        "replace": "e => e.replaceWith(e.cloneNode(true))",
        "move": "e => e.parentNode.append(e)",
        "unmatch": "e => e.className = 'gone'",
    }
    context = browser.frame(Target("css", "iframe")) if scope == "frame" else nullcontext()
    with context, EvidenceWriter(tmp_path, run_id="box", worker="") as writer:
        locator = browser._locate(ITEMS)
        expected = [locator.nth(i).bounding_box() for i in range(3)]
        assert expected[0] and expected[1] is None and expected[2]
        native = ElementHandle.bounding_box
        calls = []

        def intercept(node):
            rect = native(node)
            calls.append(node)
            if len(calls) == 1 and change != "stable":
                node.evaluate(mutations[change])
            return rect

        monkeypatch.setattr(ElementHandle, "bounding_box", intercept)
        ex = Actions(browser, writer, "test_geometry.py::batch")
        if change == "stable":
            assert ex.boxes(ITEMS, minimum=3) == [Box.of(expected[0]), Box.of(expected[2])]
        else:
            with pytest.raises(StepFailed, match="changed while measuring boxes"):
                ex.boxes(ITEMS, minimum=3)
        assert len(calls) == 3
