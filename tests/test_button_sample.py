"""Adversarial controls for the isolated Playwright button experiment."""

import json
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error, Locator

from bench import button_sample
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
@pytest.mark.parametrize("full", [False, True])
def test_same_node_same_diagnostic_with_fewer_commands(engine, target, enabled, html, full):
    page = engine.native_page()
    page.set_content(html)
    if not full:
        engine.expect_visible(target)
    separate, baseline = audit(engine, target, enabled, "separate", full=full)
    combined, candidate = audit(engine, target, enabled, "combined", full=full)
    assert candidate == baseline == FP
    assert len(combined) == 2
    assert len(separate) == (4 if full else 3)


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
@pytest.mark.parametrize("full", [False, True])
def test_no_success_on_disappearance_reversal_or_clone(
    engine, target, enabled, mutation, reason, full
):
    page = engine.native_page()
    page.set_content(BUTTON)
    page.locator("#save").evaluate("(node, disabled) => node.disabled = disabled", not enabled)
    engine.expect_visible(target)

    def change():
        page.locator("#save").evaluate(f"node => {{ {mutation} }}")

    with pytest.raises(AssertionError, match=f"^{reason}$"):
        observe(engine, target, enabled, "combined", after_state=change, full=full)


@pytest.mark.parametrize("target,hidden", [(CSS, True), (CSS, False), (ROLE, False)])
@pytest.mark.parametrize("full", [False, True])
def test_multiplicity_precedes_state_and_visibility(engine, target, hidden, full):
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
        observe(engine, target, True, "combined", after_state=duplicate, full=full)


@pytest.mark.parametrize("arm", ["separate", "combined"])
@pytest.mark.parametrize("full", [False, True])
def test_original_state_read_remains_strict(engine, arm, full):
    engine.native_page().set_content(BUTTON * 2)
    with pytest.raises(Error, match="strict mode violation"):
        observe(engine, ROLE, True, arm, full=full)


@pytest.mark.parametrize("full", [False, True])
def test_same_markup_after_navigation_has_no_state_marker(engine, full):
    page = engine.native_page()
    page.set_content(BUTTON)

    def navigate():
        page.goto("data:text/html,<title>new</title>" + BUTTON)

    with pytest.raises(AssertionError, match="^replacement$"):
        observe(engine, ROLE, True, "combined", after_state=navigate, full=full)


@pytest.mark.parametrize("full", [False, True])
def test_artificial_button_is_outside_native_button_experiment(engine, full):
    engine.native_page().set_content('<div role="button">Save</div>')
    with pytest.raises(AssertionError, match="^unsupported$"):
        observe(engine, ROLE, True, "combined", full=full)


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("hidden", ["first", "last", "both"])
def test_full_entry_must_reject_hidden_duplicates_before_filtering(engine, enabled, hidden):
    page = engine.native_page()
    page.set_content(BUTTON * 2)
    page.locator("#save").evaluate_all(
        """(nodes, args) => {
        nodes.forEach((node, i) => {
            node.hidden = args[0] === 'both' || args[0] === (i ? 'last' : 'first');
            node.disabled = !args[1];
        });
    }""",
        [hidden, enabled],
    )
    with pytest.raises(Error, match="strict mode violation: ambiguous button entry"):
        observe(engine, CSS, enabled, "combined", full=True)


@pytest.mark.parametrize("enabled", [False, True])
def test_hidden_state_cannot_reach_confirmation_even_if_next_read_would_be_visible(engine, enabled):
    page = engine.native_page()
    page.set_content(BUTTON)
    page.locator("#save").evaluate(
        """(node, enabled) => {
        node.hidden = true;
        node.disabled = !enabled;
    }""",
        enabled,
    )
    reached = []

    def reveal():
        reached.append(True)
        page.locator("#save").evaluate("node => node.hidden = false")

    with pytest.raises(AssertionError):
        observe(engine, CSS, enabled, "combined", full=True, after_state=reveal)
    assert reached == []


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("target", [ROLE, CSS])
def test_full_entry_resets_uniqueness_on_each_native_probe(engine, enabled, target, monkeypatch):
    page = engine.native_page()
    page.set_content(BUTTON)
    node = page.locator("#save")
    node.evaluate("(node, disabled) => node.disabled = disabled", enabled)
    method = "is_enabled" if enabled else "is_disabled"
    original = getattr(Locator, method)
    samples = []

    def change(locator, **kwargs):
        state = original(locator, **kwargs)
        samples.append(state)
        if len(samples) == 1:
            node.evaluate("(node, enabled) => node.disabled = !enabled", enabled)
        return state

    monkeypatch.setattr(Locator, method, change)
    assert observe(engine, target, enabled, "combined", full=True) == FP
    assert samples == [False, True]


@pytest.mark.parametrize("arm", ["separate", "combined"])
def test_full_late_state_never_opens_a_new_confirmation_budget(engine, arm, monkeypatch):
    engine.native_page().set_content(BUTTON)

    def expire():
        monkeypatch.setattr(button_sample, "time", SimpleNamespace(monotonic=lambda: float("inf")))

    with pytest.raises(AssertionError, match="late button state"):
        observe(engine, ROLE, True, arm, full=True, after_state=expire)


@pytest.mark.parametrize("arm", ["separate", "combined"])
def test_full_late_confirmation_never_counts_as_success(engine, arm, monkeypatch):
    engine.native_page().set_content(BUTTON)
    original = Locator.input_value

    def deliver_late(locator, **kwargs):
        response = original(locator, **kwargs)
        monkeypatch.setattr(button_sample, "time", SimpleNamespace(monotonic=lambda: float("inf")))
        return response

    monkeypatch.setattr(Locator, "input_value", deliver_late)
    with pytest.raises(AssertionError, match="late button sample"):
        observe(engine, ROLE, True, arm, full=True)


@pytest.mark.parametrize("enabled", [True, False])
def test_duplicate_appearing_between_state_probes_is_not_filtered(engine, enabled, monkeypatch):
    page = engine.native_page()
    page.set_content(BUTTON)
    node = page.locator("#save")
    node.evaluate("(node, disabled) => node.disabled = disabled", enabled)
    method = "is_enabled" if enabled else "is_disabled"
    original = getattr(Locator, method)
    samples = []

    def insert_duplicate(locator, **kwargs):
        state = original(locator, **kwargs)
        samples.append(state)
        if len(samples) == 1:
            node.evaluate("""node => {
                const twin = node.cloneNode(true);
                twin.hidden = true;
                node.after(twin);
                node.disabled = !node.disabled;
            }""")
        return state

    monkeypatch.setattr(Locator, method, insert_duplicate)
    with pytest.raises(Error, match="strict mode violation: ambiguous button entry"):
        observe(engine, CSS, enabled, "combined", full=True)
    assert samples == [False]
