"""Appended to the probe conftest after ND75 recording and ND76 page clocks."""

import json
import os

import pytest

if os.environ.get("PYTEST_XDIST_WORKER"):
    from testence.engine import playwright_cdp

    playwright_cdp.SELECTOR = recording(playwright_cdp.SELECTOR).replace(  # noqa: F821
        "JSON.stringify(samples)", "JSON.stringify([performance.timeOrigin,samples])"
    )


@pytest.fixture(autouse=True)
def stamp(ex, number):
    yield
    page = ex.engine._require_page()
    raw = page.locator("testence_rendered=receipt").get_attribute("data-lab", timeout=2000)
    with open(f"samples-{number}.json", "x") as stream:
        json.dump(json.loads(raw), stream)
