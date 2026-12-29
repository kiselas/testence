"""Paired timings of Playwright failure hints. No interaction is retried."""

import json
from statistics import median, quantiles
from time import perf_counter_ns

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine, _clip, _text_preview


def previous(engine, target):
    locator = engine._locate(target)
    count = locator.count()
    if count == 1:
        text = locator.inner_text(timeout=500)
        return f"1 element matches, showing {_text_preview(text)}"
    if count > 1:
        texts = [
            " ".join(locator.nth(i).inner_text(timeout=500).split()) for i in range(min(count, 3))
        ]
        shown = ", ".join(f"nth={i}: {_clip(text)!r}" for i, text in enumerate(texts))
        more = ", ..." if count > 3 else ""
        return (
            f"{count} elements match ({shown}{more}); narrow with within=Target(...) "
            "or pass an explicit nth="
        )
    return "no element matches"


def compare():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        page.set_content(
            "<section><p>A B</p><button>Open</button></section>"
            + "<button>Open</button>" * 3
            + "<p hidden>last</p>"
            + "<article>Other</article>" * 200
        )
        print(page.context.browser.version, flush=True)
        for label, target in [
            ("miss", Target("css", ".absent")),
            ("one", Target("css", "section p")),
            ("role", Target("role", "button", name="Open", within=Target("css", "section"))),
            ("two", Target("css", "p")),
            ("four", Target("role", "button", name="Open")),
        ]:
            times = [[], []]
            for i in range(54):
                pair = []
                for arm in (i % 2, 1 - i % 2):
                    start = perf_counter_ns()
                    result = engine.describe_matches(target) if arm else previous(engine, target)
                    elapsed = (perf_counter_ns() - start) / 1e6
                    pair.append(result)
                    if i >= 4:
                        times[arm].append(elapsed)
                assert pair[0] == pair[1], pair
            print(
                json.dumps(
                    {
                        "case": label,
                        "p50": [median(t) for t in times],
                        "p95": [quantiles(t, n=20, method="inclusive")[-1] for t in times],
                        "wins": sum(b < a for a, b in zip(*times)),
                    }
                ),
                flush=True,
            )
    finally:
        engine.stop()


if __name__ == "__main__":
    compare()
