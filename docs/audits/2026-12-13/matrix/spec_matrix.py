"""Only the visible event / committed text is claimed. No backend on these fixtures."""

from pathlib import Path

import pytest

from testence.engine import Target
from testence.kits import koobiq, react_select

PLAN = str(Path(__file__).with_name("plan.json"))


def result(ex, case, text, container):
    ex.expect_visible(
        Target("text", text, exact=True, within=Target("css", container)),
        intent=f"Committed result for {case}",
        claim_id=f"{case}.result",
        assertion_id=f"a.{case}",
    )


@pytest.mark.testence(plan=PLAN, case_id="mode", claims=["mode.result"])
def test_mode(ex):
    ex.goto("/stand/index.html", intent="Open the Koobiq form")
    koobiq.select(ex, "Mode").choose("Safe")
    result(ex, "mode", "mode: safe", "#log")


@pytest.mark.testence(plan=PLAN, case_id="owner", claims=["owner.result"])
def test_owner(ex):
    ex.goto("/stand/index.html", intent="Open the react-select form")
    react_select.single(ex, "Owner", nearby=True).pick("Development")
    result(ex, "owner", "owner: dev", "#log")


def save(ex, framework):
    ex.goto(f"/?framework={framework}", intent=f"Open the {framework} form")
    ex.fill(Target("role", "textbox", name="Name"), "edge-42", intent="Replace Name")
    ex.click(Target("role", "button", name="Save"), intent="Commit the form once")
    result(ex, framework, "Saved edge-42", "main")


@pytest.mark.testence(plan=PLAN, case_id="vue", claims=["vue.result"])
def test_vue(ex):
    save(ex, "vue")


@pytest.mark.testence(plan=PLAN, case_id="angular", claims=["angular.result"])
def test_angular(ex):
    save(ex, "angular")
