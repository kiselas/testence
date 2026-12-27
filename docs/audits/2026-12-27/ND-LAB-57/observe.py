"""Only read the timing buffer after all assertions and cleanup."""

import json
import os
from pathlib import Path

import pytest

from testence.engine import outcome_snapshot as snapshot

snapshot.SELECTOR = Path(os.environ["LAB57_SELECTOR"]).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def browser_clocks(ex, request):
    yield
    page = ex.engine.native_page()
    state = page.evaluate("""()=>{
        const state = window.lab57;
        state.end=performance.now();
        clearInterval(state.handle);
        return state;
    }""")
    timeline = json.loads(page.locator("testence_scan=lab57").text_content(timeout=1500))
    worker = os.environ["PYTEST_XDIST_WORKER"]
    with Path(f"{worker}.clocks").open("a", encoding="utf-8") as log:
        print(json.dumps(dict(node=request.node.nodeid, state=state, timeline=timeline)), file=log)
