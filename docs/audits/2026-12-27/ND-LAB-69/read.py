"""Pair both revisions of the same scoped CSS field check on an unchanged page."""

import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

SRC = Path(__file__).resolve().parents[4] / "src"
sys.path.insert(0, str(SRC))
from testence.engine.playwright_cdp import PlaywrightCdpEngine  # noqa: E402


def scripts(root):
    code = """import json,sys
from pathlib import Path
src=Path(sys.argv[1])
sys.path.insert(0,str(src))
import testence
from testence.engine.playwright_cdp import PlaywrightCdpEngine
assert Path(testence.__file__).resolve().parent.parent==src
print(json.dumps(PlaywrightCdpEngine._VISIBLE_CSS_VALUE))
"""
    current = PlaywrightCdpEngine._VISIBLE_CSS_VALUE
    old = json.loads(
        subprocess.check_output([sys.executable, "-B", "-c", code, str(root / "9f0456a/src")])
    )
    assert current != old
    return [old, current]


def describe(samples):
    return [
        round(median(samples), 4),
        round(sorted(samples)[math.ceil(len(samples) * 0.95) - 1], 4),
    ]


def run(root):
    scripts_ab = scripts(root)
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium-headless-shell"
    )
    engine.start()
    results = {}
    try:
        page = engine.native_page()
        for size in (3, 1000, 10000):
            page.set_content(
                "<!doctype html>"
                + '<input class="other" value="draft">' * size
                + '<input class="receipt" value="filed"><section class="panel"><input class="receipt" value="filed"></section>'
            )
            assert page.locator("section.panel").locator("input.receipt").count() == 1
            arg = ["input.receipt", "section.panel", "filed"]
            for timed in (False, True):
                # Batch only the browser clock measurements for sub-ms resolution.
                n = {3: 100, 1000: 10, 10000: 2}[size] if timed else 1
                probes = (
                    scripts_ab
                    if not timed
                    else [
                        """([args,n])=>{
                    const read=SCRIPT;
                    const start=performance.now();
                    for(let i=0;i<n;i++)if(read(args)!=='matched')throw Error('wrong control');
                    return (performance.now()-start)/n;
                }""".replace("SCRIPT", expr)
                        for expr in scripts_ab
                    ]
                )
                samples = [[], []]
                for i in range(-4, 60):
                    for mode in (0, 1) if i % 2 == 0 else (1, 0):
                        start = time.perf_counter_ns()
                        result = page.evaluate(probes[mode], [arg, n] if timed else arg)
                        elapsed = (time.perf_counter_ns() - start) / 1e6
                        if timed:
                            assert 0 <= result <= elapsed / n + 0.1
                        else:
                            assert result == "matched"
                        if i >= 0:
                            samples[mode].append(result if timed else elapsed)
                key = f"{size}-{'browser' if timed else 'python'}"
                results[key] = samples
                delta = [b - a for a, b in zip(*samples, strict=True)]
                print(key, describe(samples[0]), describe(samples[1]), describe(delta), flush=True)
    finally:
        engine.stop()
    (root / "read.json").write_text(json.dumps(results))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve())
