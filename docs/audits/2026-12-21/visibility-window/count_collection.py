"""S8-150 experiment. Compare the candidate array to a per-query count on synthetic tabs."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import strict_collection as bench
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from strict_summary import pooled

from testence.engine import Target, playwright_cdp

# Keep the selector installed for both arms. Replace neither the content
# filter nor the layout test. No production version registers these tokens.
HOOK = "let candidates;"
START = "if (token === 'start') {"
COUNT = """
        if (token === 'resetCount') {
            count = 0;
            return [];
        }
        if (token === 'markCount') {
            ++count;
            return [root];
        }
        if (token[0] === 'c') {
            if (!(count > 0)) throw new Error('count missing');
            return count > 1 || query(root, token.slice(1)) ? [root] : [];
        }
"""
ORIGINAL_CONTROLS = bench.controls
ORIGINAL_SELECT = bench.select


def counted(scope, target, candidates, text, exact):
    mode = "x" if exact else "s"
    finish = f"testence_rendered=c{mode}{json.dumps(text, ensure_ascii=False)}"
    marked = candidates.locator("testence_rendered=markCount")
    return scope.locator("testence_rendered=resetCount").or_(marked.locator(finish))


def select(name):
    if name in {"two", "combined"}:
        # Renderer.calibrate verifies the old two-read control separately.
        return ORIGINAL_SELECT(name)
    assert name == "counted"
    return patch.object(playwright_cdp, "text_collection", counted)


def controls(engine, page):
    ORIGINAL_CONTROLS(engine, page)
    field = Target("css", "output")
    hidden = '<output style="display:block;height:20px"><i hidden>Ready</i></output>'
    for exact in (True, False):
        # If filtering discards the first hidden node before seeing the
        # whole list, the diagnostic will only name two elements.
        page.set_content(hidden + "<output>Ready</output><output hidden>Ready</output>")
        try:
            engine.expect_text(field, "Ready", 500, exact=exact)
        except PlaywrightError as exc:
            assert "strict mode violation" in str(exc) and "resolved to 3 elements" in str(exc)
        else:
            raise AssertionError("missed ambiguity")
        page.set_content(hidden)
        try:
            engine.expect_text(field, "Ready", 200, exact=exact)
        except AssertionError as exc:
            assert isinstance(exc.__cause__, PlaywrightTimeout)
        else:
            raise AssertionError("stale count or hidden text")
        page.evaluate("""() => setTimeout(() => {
            document.querySelector("i").hidden=false;
        }, 130)""")
        engine.expect_text(field, "Ready", 1000, exact=exact)
        assert page.locator("i").is_visible()
        page.set_content(hidden)
        page.evaluate("""() => setTimeout(() => {
            document.body.insertAdjacentHTML("beforeend", "<output>Ready</output>");
        }, 130)""")
        try:
            engine.expect_text(field, "Ready", 1000, exact=exact)
        except PlaywrightError as exc:
            assert "strict mode violation" in str(exc) and "resolved to 2 elements" in str(exc)
        else:
            raise AssertionError("missed delayed ambiguity")
    print("count controls passed", flush=True)


def main():
    arms = ["combined", "counted"]
    if len(sys.argv) == 3 and sys.argv[2] == "--pooled":
        pooled(Path(sys.argv[1]), ("qr", "st"), arms)
        return
    source = playwright_cdp.SELECTOR
    assert source.count(HOOK) == source.count(START) == 1
    selector = source.replace(HOOK, "let count; " + HOOK).replace(START, COUNT + START)
    with (
        patch.object(playwright_cdp, "SELECTOR", selector),
        patch.object(bench, "ARMS", arms),
        patch.object(bench, "select", select),
        patch.object(bench, "controls", controls),
    ):
        bench.main()


if __name__ == "__main__":
    main()
