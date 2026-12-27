"""Adversarial controls for the isolated Playwright button experiment."""

import json

import pytest
from playwright.sync_api import Error

from bench.button_sample import BUTTON, CSS, ROLE, audit, decode, observe, register
from testence.engine.playwright_cdp import PlaywrightCdpEngine

FP: dict[str, object] = dict(
    tag="button", role="button", text="Save", classes=[], id="save", ariaLabel=None, testid=None
)


@pytest.mark.parametrize(
    "pair",
    [
        None,
        [],
        ["matched"],
        ["matched", FP, None],
        ["matched", None],
        ["matched", {}],
        ["matched", dict(FP, tag="input")],
        ["matched", dict(FP, classes="bad")],
        ["changed", FP],
        ["duplicate", FP],
        ["unknown", None],
        [True, FP],
    ],
)
def test_bad_confirmation_is_never_an_observation(pair):
    with pytest.raises(ValueError, match="invalid button sample"):
        decode(json.dumps(pair))


@pytest.fixture(scope="module")
def engine():
    driver = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        driver.start()
        register(driver)
        yield driver
    finally:
        driver.stop()


@pytest.mark.parametrize("target", [ROLE, CSS])
@pytest.mark.parametrize(
    "enabled,html",
    [
        (True, BUTTON),
        (False, f"<fieldset disabled>{BUTTON}</fieldset>"),
        (True, f"<fieldset disabled><legend>{BUTTON}</legend></fieldset>"),
        (False, f'<div role="group" aria-disabled="true">{BUTTON}</div>'),
        (True, f'<div><template shadowrootmode="open">{BUTTON}</template></div>'),
    ],
)
def test_same_node_same_diagnostic_with_one_less_command(engine, target, enabled, html):
    page = engine.native_page()
    page.set_content(html)
    engine.expect_visible(target)
    separate, baseline = audit(engine, target, enabled, "separate")
    combined, candidate = audit(engine, target, enabled, "combined")
    assert candidate == baseline == FP
    assert len(combined) + 1 == len(separate)


@pytest.mark.parametrize("target", [ROLE, CSS])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize(
    "mutation,reason",
    [
        ("node.remove()", "absent"),
        ("node.hidden = true", "absent"),
        ("node.disabled = !node.disabled", "changed"),
        ("node.replaceWith(node.cloneNode(true))", "replacement"),
    ],
)
def test_no_success_on_disappearance_reversal_or_clone(engine, target, enabled, mutation, reason):
    page = engine.native_page()
    page.set_content(BUTTON)
    page.locator("#save").evaluate("(node, disabled) => node.disabled = disabled", not enabled)
    engine.expect_visible(target)

    def change():
        page.locator("#save").evaluate(f"node => {{ {mutation} }}")

    with pytest.raises(AssertionError, match=f"^{reason}$"):
        observe(engine, target, enabled, "combined", after_state=change)


@pytest.mark.parametrize("target,hidden", [(CSS, True), (CSS, False), (ROLE, False)])
def test_multiplicity_precedes_state_and_visibility(engine, target, hidden):
    page = engine.native_page()
    page.set_content(BUTTON)

    def duplicate():
        page.locator("#save").evaluate(
            """(node, hidden) => {
            const copy = node.cloneNode(true);
            copy.disabled = true;
            copy.hidden = hidden;
            node.after(copy);
        }""",
            hidden,
        )

    with pytest.raises(Error, match="strict mode violation"):
        observe(engine, target, True, "combined", after_state=duplicate)


@pytest.mark.parametrize("arm", ["separate", "combined"])
def test_original_state_read_remains_strict(engine, arm):
    engine.native_page().set_content(BUTTON * 2)
    with pytest.raises(Error, match="strict mode violation"):
        observe(engine, ROLE, True, arm)


def test_same_markup_after_navigation_has_no_state_marker(engine):
    page = engine.native_page()
    page.set_content(BUTTON)

    def navigate():
        page.goto("data:text/html,<title>new</title>" + BUTTON)

    with pytest.raises(AssertionError, match="^replacement$"):
        observe(engine, ROLE, True, "combined", after_state=navigate)


def test_artificial_button_is_outside_native_button_experiment(engine):
    engine.native_page().set_content('<div role="button">Save</div>')
    with pytest.raises(AssertionError, match="^unsupported$"):
        observe(engine, ROLE, True, "combined")
