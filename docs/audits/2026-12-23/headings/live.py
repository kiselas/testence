"""Timing probe for the two absent headings on ND-058. Does not certify a test."""

import json
from time import perf_counter_ns

from measure import FIELDS, NAMES, plan
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.together import bind

URL = "http://127.0.0.1:15158/menu/nd058-bistro"
BUDGET = 10000


def sample(grouped: bool) -> float:
    root, checks = bind(plan(True), "page", FIELDS)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=BUDGET)
    try:
        engine.start()
        page = engine.native_page()
        with page.expect_response(
            lambda r: (
                r.request.is_navigation_request()
                and r.request.method == "GET"
                and r.frame == page.main_frame
                and r.url == URL
            )
        ) as navigation:
            engine.goto(URL)
        if navigation.value.status != 200:
            raise ValueError("different document status")
        start = perf_counter_ns()
        if grouped:
            errors = engine.observe_together(root, checks, BUDGET)
        else:
            errors = []
            for key, target in FIELDS.items():
                try:
                    engine.expect_text(target, NAMES[key], timeout_ms=BUDGET)
                except AssertionError as exc:
                    if not isinstance(exc.__cause__, PlaywrightTimeoutError):
                        raise
                    errors.append("mismatch")
                else:
                    errors.append(None)
        elapsed = (perf_counter_ns() - start) / 1e6
        if errors != ["mismatch", "mismatch"] or elapsed < BUDGET * (1 if grouped else 2) * 0.99:
            raise ValueError("unexpected result on the known failing page")
        return round(elapsed, 3)
    finally:
        engine.stop()


if __name__ == "__main__":
    pairs = []
    for order in ((False, True), (True, False)):
        times = {arm: sample(arm) for arm in order}
        pairs.append([times[False], times[True]])
    print(json.dumps({"pairs_ms": pairs}))
