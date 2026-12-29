"""Exercise setup exhaustion at the collection boundary and at the public or_ hook."""

from types import SimpleNamespace
from unittest.mock import patch

from assembly import direct, driver, original
from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target


def exercise(engine, fn, hook):
    clock = SimpleNamespace(now=0)
    steps = []
    calls = []
    chain = Locator.or_

    def setup(left, right):
        steps.append("or")
        if hook == "or":
            clock.now = 250
        return chain(left, right)

    def collection(*args):
        combined = fn(*args)
        if hook == "collection":
            clock.now = 250
        return combined

    def stop(locator, *, state, timeout):
        calls.append((state, timeout))
        raise RuntimeError("intercepted browser dispatch")

    with (
        patch.object(driver, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000)),
        patch.object(driver, "text_collection", collection),
        patch.object(Locator, "or_", setup),
        patch.object(Locator, "wait_for", stop),
    ):
        try:
            engine.expect_text(Target("css", "output"), "Saved", timeout_ms=250)
        except AssertionError as exc:
            assert isinstance(exc.__cause__, PlaywrightTimeout)
            assert "no time" in str(exc.__cause__) and not calls and clock.now == 250
        except RuntimeError as exc:
            assert str(exc) == "intercepted browser dispatch"
            assert fn is direct and hook == "or" and not steps and clock.now == 0
            assert calls == [("visible", 250)]
        else:
            raise AssertionError("unverified success")
    assert len(steps) == (2 if fn is original else 0)
    print(fn.__name__, hook, len(steps), clock.now, calls)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    engine = driver.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        engine.native_page().set_content("<output>Saved</output>")
        for fn in (original, direct):
            for hook in ("collection", "or"):
                exercise(engine, fn, hook)
    finally:
        engine.stop()
