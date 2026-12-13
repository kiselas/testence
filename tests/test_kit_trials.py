"""Only supported action syntax may enter the synthetic trial project."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def grammar():
    path = Path(__file__).parents[1] / "bench/kit_trials/actions.py"
    spec = importlib.util.spec_from_file_location("kit_trial_actions", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "line",
    [
        "ex.click(Target('role','button', name=extract()))",
        "ex.click(Target('role','button', name='Open', nth=0))",
        "ex.click(Target('role','option', name='Rome', exact=False))",
        "ex.goto('/other')",
        "ex.click(Target('text','Save')); ex.click(Target('text','Save'))",
        "mui.autocomplete(ex, 'City').choose(dynamic_value)",
        "vue.teleport(ex,'Invoice').click('Review', optional=True)",
        "ex.expect_visible(Target('text','looks right'))",
    ],
)
def test_untrusted_or_unrelated_actions_are_rejected(grammar, line):
    with pytest.raises((ValueError, SyntaxError)):
        grammar.validate([line])


def test_pairing_is_limited_to_opening_and_choosing(grammar):
    open_field = "ex.click(Target('role', 'combobox', name='Origin'))"
    option = "ex.click(Target('role', 'option', name='Rome'))"
    assert grammar.validate([open_field, option]) == [open_field, option]
    with pytest.raises(ValueError):
        grammar.validate([open_field, open_field])
    with pytest.raises(ValueError):
        grammar.validate([option, open_field])
    kit = "angular_material.select(ex, 'Origin').choose('Rome')"
    assert grammar.validate([kit]) == [kit]
    with pytest.raises(ValueError):
        grammar.validate([kit], assisted=False)
