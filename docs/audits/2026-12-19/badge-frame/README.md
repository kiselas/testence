# S8-87 · First visible text after navigation

## Question

Does waking up on an animation frame reduce time to a confirmed cart
count? Keep the exact strict Testence text assertion and a single 10 s
deadline. Reject any stale value passing, or any result that simply moves
time between waits. No engine change from this experiment.

Windows 11 build 26300, Python 3.13.11, Testence 2dd1373, Playwright
1.62.0, bundled Chromium 151.0.7922.34. Local synthetic application
04f436f9, Vite 8.4.2, test branch dd80db1a. One browser at a time,
fresh contexts with one warm-up per process. No CI or external targets.

In the successful entries of test.waits.top on nd058-062 and nd058-073,
the admin dashboard heading accounted for 21.65 and 21.55 seconds.
The cart count accounted for 16.72 and 16.84 seconds. These are lower
bounds from the per-test top lists. All six failed engine waits on
nd058-073 were text assertions, totaling 60.03 seconds. Preserve their
deadlines. The experiments below isolate an ordinary successful load.

## Frame measurement

From the application's `tests_e2e/testence`, with its disposable stand
running on loopback and `$tv` the Testence interpreter, run each series
three times in separate processes. Raw files stay under ignored `.local`.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-project --python $tv python stand/bench_badge_frame.py
$env:PYTHONPATH="$PWD"
uv run --no-project --python $tv python .local/candidate-887.py
```

The first series alternates instrumented and plain loads within 12 pairs
per process. The frame probe records the first unique badge with nonempty
bounds, visible style and rendered text 0. It produces no verdict. Both
sides call the same engine goto and exact expect_text.

| Median over 36 contexts per arm (ms) | Plain | Instrumented |
| --- | ---: | ---: |
| Navigation | 451.46 | 452.27 |
| Assertion | 282.31 | 274.97 |
| End-to-end | 741.57 | 732.28 |

Paired instrumentation cost was +0.79 ms at the median, positive in
19/36 pairs. The first matching frame appeared at 671.05 ms. The gap
from that candidate to the post-assertion sample was 57.25 ms at the
median (48.1 to 85.8 ms), including a protocol read and renderer work.
It cannot be attributed entirely to waiting. Receipts ready-32132786057000,
ready-32211886330100 and ready-32240191336400, each with a .json suffix.

## Frame hint before the standard assertion

The second series compares direct expect_text with an extra
`page.wait_for_function` on animation frames, with the same predicate
as above. After disposing the handle, pass only remaining whole
milliseconds to the original exact assertion. Fail on any late reply.
The synthetic control changes a visible 0 to 10 between the hint and
the real assertion. All three controls failed the stale value as required.

| Metric (ms) | Direct median | With hint median | Median paired saving | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Navigation through confirmation | 722.98 | 723.37 | -4.97 | 11/36 |
| Entire wait | 281.12 | 286.19 | -6.37 | 14/36 |
| Final assertion alone | 281.12 | 72.10 | 210.46 | 36/36 |

The additional wait made the isolated last call look faster in every
pair. Across all pairs the entire wait increased by 184.9 ms and elapsed
time increased by 491.7 ms. Keep the existing implementation. Next
separate document readiness, module loading and first data delivery
on a built frontend. Preserve all browser actions and compare verified
outcomes before considering a different local server.

Local receipts candidate-32296215887400, candidate-32325588789300,
candidate-32355048992800 with .json suffix. The throwaway script is
reproduced below for a clean checkout.

```python
import json
import math
import statistics as st
import time
from pathlib import Path

from stand.bench_badge_frame import BADGE, MENU, ORIGIN, PlaywrightCdpEngine

JS = """()=>{const m=document.querySelectorAll('.cart-count-badge');if(m.length!==1)return false;
const n=m[0], b=n.getBoundingClientRect();
return b.width>0 && b.height>0 && getComputedStyle(n).visibility==='visible' && n.innerText.trim()==='0'}"""
e = PlaywrightCdpEngine(base_url=ORIGIN, headed=False, debug_port=0)
e.start()
rows = []
try:
    for i in range(-1, 12):
        for mode in [False] if i < 0 else [bool(i % 2), not bool(i % 2)]:
            e.reset_session()
            p = e.native_page()
            t = time.perf_counter()
            e.goto(MENU)
            nav = time.perf_counter()
            deadline = nav + 10
            if mode:
                handle = p.wait_for_function(JS, timeout=10000, polling="raf")
                handle.dispose()
            hint = time.perf_counter()
            ms = math.floor((deadline - hint) * 1000)
            assert ms > 0
            e.expect_text(BADGE, "0", timeout_ms=ms, exact=True)
            end = time.perf_counter()
            assert end <= deadline
            if i >= 0:
                rows.append(
                    dict(
                        mode=mode,
                        total=(end - t) * 1000,
                        wait=(end - nav) * 1000,
                        final=(end - hint) * 1000,
                    )
                )
    e.reset_session()
    p = e.native_page()
    p.set_content('<span class="cart-count-badge">0</span>')
    handle = p.wait_for_function(JS, timeout=1000, polling="raf")
    handle.dispose()
    p.locator(".cart-count-badge").evaluate("el=>el.textContent='10'")
    try:
        e.expect_text(BADGE, "0", timeout_ms=420, exact=True)
    except AssertionError:
        print("stale value caught")
    else:
        raise AssertionError("stale value escaped")
finally:
    e.stop()
path = Path(".local", f"candidate-{time.perf_counter_ns()}.json")
with path.open("x") as out:
    json.dump(rows, out)
print(path)
for k in ("total", "wait", "final"):
    a, b = ([r[k] for r in rows if r["mode"] == m] for m in [False, True])
    d = [x - y for x, y in zip(a, b, strict=True)]
    print(
        k,
        round(st.median(a), 2),
        round(st.median(b), 2),
        round(st.median(d), 2),
        sum(x > 0 for x in d),
    )
```
