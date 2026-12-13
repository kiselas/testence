"""One browser sample must satisfy every reactive-view condition."""

import pytest

from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.view import validate_view
from testence.kits import koobiq

from .kit_stand import open_stand, stand, stand_engine  # noqa: F401


@pytest.mark.parametrize(
    "checks",
    [
        [],
        [{"css": "x", "count": 1}] * 17,
        [{"css": "div", "count": 0}],
        [None],
        [{"css": "foo", "testid": "bar"}],
        [{"testid": "a", "text": "x", "count": 1}],
        [{"css": "div", "texts": []}],
        [{"css": "div", "texts_any_order": [2]}],
        [{"css": "div", "count": True}],
        [{"css": "div", "count": -1}],
        [{"css": "div", "attributes": {"aria-busy": False}}],
        [{"css": "div", "attributes": {}}],
        [{"css": " ", "value": ""}],
        [{"css": "div", "unknown": 123}],
        [{"testid": "a", "text": 1}],
    ],
)
def test_bad_view(checks):
    with pytest.raises(ValueError):
        validate_view(checks, 3000)


@pytest.fixture
def ex(stand_engine, tmp_path):  # noqa: F811
    return open_stand(stand_engine, tmp_path)


def test_real_koobiq_select_closes_and_logs_one_choice(ex):
    mode = koobiq.select(ex, "Mode")
    # Mounting Router views logs the initial General tab before this action.
    # Count every new entry, including duplicate or unrelated events.
    ex.wait_for_view([{"css": "#log li", "texts": ["tab: general"]}])
    new_entries = f"#log li:nth-child(n+{ex.count(Target('css', '#log li')) + 1})"
    mode.choose("Safe")
    ex.wait_for_view(
        [{"css": new_entries, "texts": ["mode: safe"]}, {"css": "[role=listbox]", "count": 0}]
    )
    mode.expect_value("Safe")


def test_view_re_resolves_after_remount_and_checks_application_marker(ex):
    ex.engine.evaluate("""() => {
        document.body.innerHTML = '<div id="root" data-ready="false"><input value="old"></div>';
        requestAnimationFrame(() => {
            document.querySelector('#root').outerHTML =
                '<div id="root" data-ready="true"><input value="new"><b data-testid="n">4</b></div>';
        });
    }""")
    ex.wait_for_view(
        [
            {"css": "#root", "attributes": {"data-ready": "true"}},
            {"css": "input", "value": "new"},
            {"testid": "n", "text": "4"},
        ]
    )


def test_mutually_exclusive_states_never_match_together(ex):
    ex.engine.evaluate("""() => {
        document.body.innerHTML = '<b id="total">4</b><i>old</i>';
        window.flip = setInterval(() => {
            const ready = document.querySelector('i').innerText === 'old';
            document.body.innerHTML = ready ? '<b id="total">0</b><i>new</i>' :
                                              '<b id="total">4</b><i>old</i>';
        }, 25);
    }""")
    try:
        with pytest.raises(StepFailed, match="did not hold together"):
            with ex.soft("checks"):
                ex.wait_for_view(
                    [{"css": "#total", "text": "4"}, {"css": "i", "text": "new"}], timeout_ms=200
                )
    finally:
        ex.engine.evaluate("() => clearInterval(window.flip)")


def test_view_requires_exact_multiplicity_visibility_and_order(ex):
    ex.engine.evaluate("""() => {
        document.body.innerHTML = '<i>A</i><i>A</i><i>B</i><b hidden>B</b>';
    }""")
    ex.wait_for_view(
        [
            {"css": "i", "texts_any_order": ["B", "A", "A"]},
            {"css": "i", "texts": ["A", "A", "B"]},
            {"css": "b", "count": 1},
        ]
    )
    for check in [
        {"css": "i", "texts": ["B", "A", "A"]},
        {"css": "i", "texts_any_order": ["B", "B", "A"]},
        {"css": "i", "text": "A"},
        {"css": "b", "text": "B"},
    ]:
        with pytest.raises(AssertionError):
            ex.engine.wait_for_view([check], timeout_ms=100)


def test_project_test_id_does_not_fall_back_to_another_element(ex, monkeypatch):
    monkeypatch.setattr(ex.engine, "test_id_attribute", "data-qa")
    ex.engine.evaluate("""() => {
        document.body.innerHTML = '<b data-testid="n">stale</b><b data-qa="n">selected</b>';
    }""")
    ex.wait_for_view([{"testid": "n", "text": "selected"}])
    with pytest.raises(AssertionError):
        ex.engine.wait_for_view([{"testid": "n", "text": "stale"}], timeout_ms=100)


def test_frame_scope_and_quoted_testid(ex):
    ex.engine.evaluate("""() => {
        const iframe = document.createElement('iframe');
        iframe.srcdoc='<b>child</b>';
        document.body.replaceChildren(iframe);
    }""")
    with ex.frame(Target("css", "iframe")):
        ex.wait_for_view([{"css": "b", "text": "child"}])
    ex.engine.evaluate("""() => {
        const label = document.createElement('label');
        label.dataset.testid = 'a"] , *';
        label.textContent = 'quoted';
        document.body.append(label);
    }""")
    ex.wait_for_view([{"testid": 'a"] , *', "text": "quoted"}])
