"""Detect a change between Playwright's selector resolution and its callback."""

import json
import os
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright
from trial import CHANNEL


def main(src):
    sys.path.insert(0, str(src))
    import testence
    from testence.engine.playwright_cdp import PlaywrightCdpEngine as Engine

    assert Path(testence.__file__).resolve().parent.parent == src
    check = Engine._VISIBLE_VALUE
    probe = """nodes => {
        const verdict=(CHECK)(nodes, 'filed');
        const live = document.querySelectorAll('[data-testid="receipt"]');
        return [nodes.length,live.length,verdict,live[0]===nodes[0]];
    }""".replace("CHECK", check)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=CHANNEL, headless=True, args=["--remote-debugging-port=0"]
        )
        try:
            page = browser.new_page()
            page.set_content("""<input data-testid="receipt" value="draft">
            <script>
            window.arm=delay=>{
                clearTimeout(window.t);
                const field=document.querySelector('input');
                if(field.nextElementSibling?.tagName==='INPUT') field.nextElementSibling.remove();
                field.value="draft";
                const duplicate=()=>{
                    field.after(field.cloneNode());
                    field.value="filed";
                };
                if(delay<0) duplicate();
                else if(delay<100) window.t=setTimeout(duplicate,delay);
            };
            </script>""")
            locator = page.get_by_test_id("receipt")
            result = Counter()
            for i in range(60):
                for delay in (-1, 100, 1, 2, 3, 4):
                    page.evaluate("d=>window.arm(d)", delay)
                    selected, live, state, same = locator.evaluate_all(probe)
                    assert same and (selected, live, state) in (
                        (1, 1, "different"),
                        (1, 2, "matched"),
                        (2, 2, "ambiguous"),
                    )
                    if delay == -1:
                        assert state == "ambiguous"
                    if delay == 100:
                        assert state == "different"
                    result[delay, selected, live, state] += 1
            print(json.dumps([(*k, n) for k, n in sorted(result.items())]))
        finally:
            browser.close()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve())
