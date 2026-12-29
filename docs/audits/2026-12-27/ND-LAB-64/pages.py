"""Count stale successes using the actual engine and measure both browser calls."""

import json
import math
import os
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from testence.engine import Target  # noqa: E402
from testence.engine.playwright_cdp import PlaywrightCdpEngine  # noqa: E402


def main(root):
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium-headless-shell"
    )
    engine.start()
    try:
        page = engine.native_page()
        field = Target("testid", "receipt")
        page.set_content("""<input data-testid="receipt" value="draft">
        <script>
        window.arm=delay=>{
            const field=document.querySelector('input');
            if(field.nextElementSibling?.tagName==='INPUT') field.nextElementSibling.remove();
            field.value='draft';
            setTimeout(()=>{
                field.after(field.cloneNode());
                field.value="filed";
            },delay);
        };
        </script>""")
        blocked = 0
        for _ in range(60):
            for delay in (1, 2, 3, 4):
                page.evaluate("d=>window.arm(d)", delay)
                try:
                    engine.expect_visible_value(field, "filed", timeout_ms=1000)
                except AssertionError as exc:
                    assert "multiple controls match" in str(exc)
                    blocked += 1
                else:
                    raise AssertionError("Matched an ambiguous field")
        print("ambiguous", blocked)
        samples = {}
        for count in (3, 1000, 10000):
            page.set_content(
                '<input data-testid="other" value="filed">' * count
                + '<input data-testid="receipt" value="filed">'
            )
            engine.expect_visible_value(field, "filed")
            locator = page.get_by_test_id("receipt")
            assert locator.count() == 1
            old, new = [], []
            for i in range(80):
                for direct in (bool(i % 2), not i % 2):
                    start = time.perf_counter_ns()
                    if direct:
                        result = page.evaluate(engine._VISIBLE_TEST_ID_VALUE, ["receipt", "filed"])
                    else:
                        result = locator.evaluate_all(engine._VISIBLE_VALUE, "filed")
                    ms = (time.perf_counter_ns() - start) / 1e6
                    assert result == "matched"
                    (new if direct else old).append(ms)
            for name, rows in zip(("old", "new"), (old, new), strict=True):
                print(
                    count,
                    name,
                    len(rows),
                    median(rows),
                    sorted(rows)[math.ceil(0.95 * len(rows)) - 1],
                    max(rows),
                )
            print(count, "paired", median(y - x for x, y in zip(old, new, strict=True)))
            samples[count] = [old, new]
        (root / "pages.json").write_text(json.dumps(samples))
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]))
