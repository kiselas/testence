"""An Actions timeline may span more than one Playwright context."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence import timing
from testence.debug import debug
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.metrics import load_run

PAIR = """
from testence.engine import Target


def test_pair(ex):
    main = ex.engine
    button = Target("css", "button")
    field = Target("css", "input")
    page = '''data:text/html,<input><button onclick="this.textContent=document.querySelector('input').value">Send</button>'''
    ex.goto(page, intent="Open operator")
    guest = main.sibling()
    try:
        # Preparing a second context outside Actions must not import its history.
        guest.goto(page)
        guest.fill(field, "setup")
        for value in ("guest-alpha", "guest-beta"):
            with ex.step("Guest on a second device"):
                ex.engine = guest
                try:
                    with ex.step("Send a fresh value"):
                        ex.fill(field, value)
                        ex.click(button)
                        ex.expect_text(button, value)
                finally:
                    ex.engine = main
            guest.reset_taps()
        guest.click(button)
        assert [e["op"] for e in guest.wait_ledger()].count("click") == 1
        ex.expect_text(button, "Send")
        ex.fill(field, "operator")
        ex.click(button)
        ex.expect_text(button, "operator")
        assert [e["op"] for e in main.wait_ledger()].count("click") == 1
    finally:
        guest.stop()
"""


def test_independent_contexts_share_only_the_actions_budget(tmp_path):
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (tmp_path / "test_pair.py").write_text(PAIR)
    result = debug(tmp_path, "test_pair.py::test_pair")
    assert result["exit_code"] == 0, result["output_tail"]
    events = load_run(Path(result["run_dir"]))
    (waits,) = (e for e in events if e["kind"] == "test.waits")
    by_op = waits["by_op"]
    expected = {"click": 3, "fill": 3, "expect_text": 4, "goto": 1}
    assert {name: by_op[name]["n"] for name in expected} == expected
    for name in expected:
        assert by_op[name]["outcomes"] == {"ok": {"n": expected[name], "ms": by_op[name]["ms"]}}
    assert waits["ops"] == sum(row["n"] for row in by_op.values())
    assert waits["waited_ms"] == round(sum(row["ms"] for row in by_op.values()), 1)
    assert "guest-" not in json.dumps(waits)
    report = timing.load(Path(result["run_dir"]))
    outcomes = report["wait_outcomes"]["by_op"]
    assert {name: outcomes[name]["ok"]["n"] for name in expected} == expected
    assert report["waited_ms"] == waits["waited_ms"]


def timeline():
    primary, guest = PlaywrightCdpEngine(), PlaywrightCdpEngine()
    actions = Actions(primary, SimpleNamespace(emit=lambda *a, **kw: None), "pair")
    entries = []
    actions._secondary_waits = (primary, entries)
    actions.engine = guest
    return actions, primary, guest, entries


def test_nested_siblings_capture_only_the_current_step_once():
    ex, main, first, rows = timeline()
    second = PlaywrightCdpEngine()
    with ex.step("First"):
        with first._measure("click", "private selector"):
            with first._measure("evaluate", nested_in="click"):
                pass
        ex.engine = second
        try:
            with ex.step("Second"):
                with first._measure("goto"), main._measure("goto"):
                    pass
                with second._measure("fill", "private label"):
                    pass
        finally:
            ex.engine = first
        ex.engine = main
        try:
            with ex.step("Primary"), first._measure("reload"):
                pass
        finally:
            ex.engine = first
        with first._measure("expect_text", "private text"):
            pass
    with first._measure("goto"), second._measure("goto"):
        pass
    assert [row["op"] for row in rows] == ["click", "fill", "expect_text"]
    assert [row["ms"] for row in rows] == [
        first.wait_ledger()[1]["ms"],
        second.wait_ledger()[0]["ms"],
        first.wait_ledger()[4]["ms"],
    ]
    assert len(main.wait_ledger()) == 1
    assert "private" not in json.dumps(rows)
    assert first.wait_ledger()[1]["detail"] == "private selector"


def test_failed_operation_and_reset_do_not_leak_into_the_next_step():
    ex, main, guest, rows = timeline()
    with pytest.raises(StepFailed):
        with ex.step("Failure"), guest._measure("expect_text", "private"):
            raise AssertionError("different")
    guest.reset_taps()
    with guest._measure("click"):
        pass
    ex.engine = main
    with ex.step("Operator"), guest._measure("fill"):
        pass
    assert [(row["op"], row["ok"]) for row in rows] == [("expect_text", False)]
    assert "private" not in json.dumps(rows)


def test_soft_failure_restores_parent_scope():
    ex, _, guest, rows = timeline()
    with pytest.raises(StepFailed):
        with ex.soft("Two facts"):
            with ex.step("Missing", check=True), guest._measure("expect_count"):
                raise AssertionError("missing")
            with ex.step("Still measured", check=True), guest._measure("expect_text"):
                pass
    with guest._measure("click"):
        pass
    assert [(row["op"], row["ok"]) for row in rows] == [
        ("expect_count", False),
        ("expect_text", True),
    ]


def test_pre_step_writer_error_leaves_no_capture():
    ex, _, guest, rows = timeline()

    def fail(*args, **kwargs):
        raise RuntimeError("no writer")

    ex.writer.emit = fail
    with pytest.raises(RuntimeError, match="no writer"), ex.step("Cannot record"):
        pytest.fail("unreachable")
    with guest._measure("click"):
        pass
    assert not rows


def test_secondary_render_and_outcomes_are_preserved_without_free_text():
    ex, _, guest, rows = timeline()
    guest.element_fingerprint = lambda target: None
    guest._render_due = True
    with ex.step("Rendered", Target("css", "button")):
        with guest._measure("observe_together") as row:
            row["condition"] = "ambiguous"
        with guest._measure("expect_table") as row:
            row["condition"] = "matched"
        with guest._measure("open(navigate)") as row:
            row["router_probe"] = "fallback"
        with guest._measure("private operation", "private detail") as row:
            row["selector"] = "private field"
        with guest._measure("expect_table") as row:
            row["condition"] = "private outcome"
    assert [row["op"] for row in rows] == [
        "wait_until_rendered(skipped)",
        "observe_together",
        "expect_table",
        "open(navigate)",
        "other",
        "expect_table",
    ]
    assert rows[1]["condition"] == "ambiguous"
    assert rows[2]["condition"] == "matched"
    assert rows[3]["router_probe"] == "fallback"
    assert "private" not in json.dumps(rows)
