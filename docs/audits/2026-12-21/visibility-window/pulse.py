"""Exercise a short-lived real state between long polls. Never infer persistence."""

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from tail import TARGET, cap_tail

from testence.engine.playwright_cdp import PlaywrightCdpEngine


def sample(engine, page, old, *, delay=2750, budget=5000):
    page.set_content('<output id="signal" hidden>Saved</output>')
    page.evaluate(
        """delay => {
        window.seen=[];
        const el=document.querySelector('#signal');
        function mark(hidden) {
            el.hidden=hidden;
            window.seen.push([performance.now(),!!el.getBoundingClientRect().width]);
        }
        setTimeout(()=>{mark(false);setTimeout(()=>mark(true),220)},delay)
    }""",
        delay,
    )
    with cap_tail(engine, old) as calls:
        try:
            engine.expect_visible(TARGET, timeout_ms=budget)
        except AssertionError as exc:
            assert isinstance(exc.__cause__, PlaywrightTimeout)
            detected = False
        else:
            detected = True
        assert (2450 in calls) != old
    # In both arms independently prove the pulse really occurred, and
    # require the final hidden state even when appearance was missed.
    page.wait_for_function("() => window.seen.length===2", timeout=2000)
    engine.expect_hidden(TARGET, timeout_ms=1000)
    marks = page.evaluate("window.seen")
    assert [visible for _, visible in marks] == [True, False]
    duration = round(marks[1][0] - marks[0][0], 1)
    print(
        "baseline" if old else "engine",
        "start ms",
        delay,
        "duration ms",
        duration,
        "detected",
        detected,
        flush=True,
    )
    return detected


def main():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        for old in (True, False, False, True):
            detected = sample(engine, page, old)
            if not old:
                assert detected, "candidate missed visible state"
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
