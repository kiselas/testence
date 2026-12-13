"""Browser checks for exact kit addressing and portalled options."""

from __future__ import annotations

from urllib.parse import quote

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.kits import antd, mui


@pytest.fixture
def ex(tmp_path):
    engine = PlaywrightCdpEngine("http://localhost", headed=False, timeout_ms=700)
    engine.start()
    html = """<section aria-label="First" role="region">
      <label for="city">City</label><input id="city" role="combobox"
        onclick="this.setAttribute('aria-controls','city-list')">
      </section><section aria-label="Other" role="region">
      <input role="combobox" aria-label="City"></section>
      <ul id="city-list" role="listbox"><li role="option" onclick="document.body.dataset.choice='rome'">Rome</li></ul>
      <ul role="listbox"><li role="option">Rome</li></ul>
      <section role="region" aria-label="Orders"><table><tbody>
      <tr data-row-key="ORD-1"><td><button onclick="document.body.dataset.row='one'">Open</button></td></tr>
      <tr data-row-key="ORD-2"><td><button>Open</button></td></tr>
      </tbody></table></section>"""
    engine.goto("data:text/html," + quote(html))
    writer = EvidenceWriter(tmp_path / "evidence")
    actions = Actions(engine, writer, "react-extra")
    try:
        yield actions
    finally:
        writer.close()
        engine.stop()


def test_autocomplete_scopes_combobox_and_uses_controlled_portal(ex):
    mui.autocomplete(ex, "City", within=Target("role", "region", name="First")).choose("Rome")
    assert ex.read_js("read choice", "() => document.body.dataset.choice") == "rome"


def test_autocomplete_rejects_duplicate_combobox_and_options(ex):
    with pytest.raises(StepFailed):
        mui.autocomplete(ex, "City").choose("Rome")
    ex.engine.eval_js(
        "document.querySelector('#city-list').innerHTML += '<li role=option>Rome</li>'"
    )
    with pytest.raises(StepFailed):
        mui.autocomplete(ex, "City", within=Target("role", "region", name="First")).choose("Rome")


def test_table_region_row_and_button(ex):
    orders = antd.table(ex, "Orders")
    assert isinstance(orders.row("ORD-1"), Target)
    orders.click("ORD-1", "Open")
    assert ex.read_js("read row", "() => document.body.dataset.row") == "one"
    with pytest.raises(StepFailed):
        orders.click("ORD-1", "Op")


def test_named_table_and_ambiguous_region(ex):
    ex.engine.eval_js("document.querySelector('table').setAttribute('aria-label','Orders')")
    antd.table(ex, "Orders").click("ORD-1", "Open")
    ex.engine.eval_js(
        "document.body.insertAdjacentHTML('beforeend', '<section role=region aria-label=Orders><table></table></section>')"
    )
    with pytest.raises(AssertionError, match="ambiguous"):
        antd.table(ex, "Orders")


def test_missing_popup_binding_does_not_click_an_unrelated_option(ex):
    with pytest.raises(AssertionError, match="one listbox"):
        mui.autocomplete(ex, "City", within=Target("role", "region", name="Other")).choose("Rome")
    assert ex.read_js("no selection", "() => !document.body.dataset.choice")


def test_duplicate_row_key_is_ambiguous_even_with_just_one_button(ex):
    ex.engine.eval_js("""document.querySelector("tbody").insertAdjacentHTML(
        'beforeend','<tr data-row-key="ORD-1"><td>duplicate</td></tr>')""")
    with pytest.raises(StepFailed):
        antd.table(ex, "Orders").click("ORD-1", "Open")
    assert ex.read_js("no selection", "() => !document.body.dataset.row")
