"""Synthetic browser checks for portal and controlled-listbox addressing."""

import pytest

from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.kits import angular_material, vue

from .kit_stand import open_stand, stand, stand_engine  # noqa: F401


@pytest.fixture
def ex(stand_engine, tmp_path):  # noqa: F811
    actions = open_stand(stand_engine, tmp_path)
    stand_engine.timeout_ms = 700
    return actions


def page(ex, html):
    ex.engine.evaluate("html => { document.body.innerHTML = html; }", html)


def test_teleport_clicks_named_portal_button_once(ex):
    page(
        ex,
        """<div id="app"><button>Accept</button></div>
      <div role="dialog" aria-label="Confirm"><button onclick="this.textContent += '!'">Accept</button></div>""",
    )
    dialog = vue.teleport(ex, "Confirm")
    ex.expect_visible(dialog.target)
    dialog.click("Accept")
    ex.expect_text(dialog.button("Accept!"), "Accept!")


def test_teleport_rejects_dialog_inside_app(ex):
    page(
        ex,
        '<div id="app"><div role="dialog" aria-label="Confirm"><button>Accept</button></div></div>',
    )
    with pytest.raises(AssertionError, match="inside #app"):
        vue.teleport(ex, "Confirm").click("Accept")


def test_teleport_rejects_duplicate_named_dialogs(ex):
    page(
        ex,
        """<div id="app"></div><div role="dialog" aria-label="Confirm"><button>Accept</button></div>
      <div role="dialog" aria-label="Confirm"><button>Accept</button></div>""",
    )
    with pytest.raises(StepFailed):
        vue.teleport(ex, "Confirm").click("Accept")


def test_select_uses_scoped_combobox_and_its_controlled_list(ex):
    page(
        ex,
        """<div id="one"><button role="combobox" aria-label="City" aria-controls="cities"
        onclick="document.getElementById('cities').hidden = false">Select</button></div>
      <div id="two"><button role="combobox" aria-label="City" aria-controls="other">Select</button></div>
      <div role="listbox" id="other"><div role="option">Rome</div></div>
      <div role="listbox" id="cities" hidden><div role="option" onclick="this.textContent += '!'">Rome</div>
        <div role="option">Rome East</div></div>""",
    )
    angular_material.select(ex, "City", within=Target("css", "#one")).choose("Rome")
    ex.expect_text(Target("role", "option", name="Rome!"), "Rome!")
    ex.expect_text(Target("role", "option", name="Rome"), "Rome")


def test_select_rejects_duplicate_options(ex):
    page(
        ex,
        """<button role="combobox" aria-label="City" aria-controls="cities">Select</button>
      <div role="listbox" id="cities"><div role="option">Rome</div><div role="option">Rome</div></div>""",
    )
    with pytest.raises(StepFailed):
        angular_material.select(ex, "City").choose("Rome")
