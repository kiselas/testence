"""Private, one-worker dashboard experiment. Never dispatch a second check."""

from threading import get_ident
from time import perf_counter_ns
from unittest.mock import patch

from testence.engine import playwright_cdp, playwright_wait
from testence.timing_visibility import sample

HEADING = "role='heading' name='Аналитика'"
CASES = frozenset(f"banquets.ru.core-{n}" for n in range(442, 466))


class HeadingWindows:
    """Supply the experimental schedule only during one matching expect_visible."""

    def __init__(self, mode):
        self.owner = get_ident()
        self.normal = playwright_cdp._VISIBILITY_WINDOWS
        if mode not in ("split", "joined") or playwright_wait._driver_version != "1.62.0":
            raise ValueError("Unsupported visibility experiment")
        if self.normal != (100,) * 3 + (250,) * 6 + (2450,) * 3:
            raise ValueError("Unexpected baseline")
        self.schedule = self.normal if mode == "split" else (100, 200, *self.normal[3:])
        self.current = None
        self.active = False
        self.errors = 0
        self.rows = []

    def __iter__(self):
        # The engine only iterates this constant for plain visible waits.
        # It retains its original clock, timeout handling and tail logic.
        if get_ident() == self.owner and self.active and self.current is not None:
            if self.selected:
                self.errors += 1
            else:
                self.selected = True
                return iter(self.schedule)
        return iter(self.normal)

    def abort(self):
        if self.current is not None:
            self.errors += 1
            self.current = self.page = None

    def start(self, seq, data, page):
        if self.current is not None:
            self.abort()
            return
        if (
            data.get("case_id") not in CASES
            or data.get("step") != "s6"
            or data.get("variant_id") != "default"
            or type(data.get("depth")) is not int
            or data["depth"] != 0
            or not data.get("proof_id")
            or not data.get("attempt_id")
            or data.get("weakenings") != []
            or data.get("target") != HEADING
            or page is None
        ):
            return
        self.current = seq
        self.page = page
        self.selected = False
        self.confirmed = None
        self.observed = None
        self.calls = []

    def finish(self, seq, sent):
        if (
            self.current is None
            or not self.selected
            or self.observed is None
            or self.confirmed is None
            or sent <= self.confirmed
        ):
            self.errors += 1
        else:
            self.rows.append([seq, *self.observed, self.current, self.calls, sent - self.confirmed])
        self.current = self.page = None

    def install(self, patches):
        engine = playwright_cdp.PlaywrightCdpEngine
        expect, node, record = engine.expect_visible, engine._wait_for_node, engine._record_wait

        def visible(instance, target, timeout_ms=None):
            if get_ident() != self.owner or self.current is None:
                return expect(instance, target, timeout_ms)
            if (
                self.active
                or self.selected
                or instance._scope is not self.page
                or target.describe() != HEADING
            ):
                self.errors += 1
                return expect(instance, target, timeout_ms)
            self.active = True
            try:
                return expect(instance, target, timeout_ms)
            finally:
                self.active = False

        def wait(locator, state, timeout_ms, *, text=False):
            if get_ident() != self.owner or not self.active:
                return node(locator, state, timeout_ms, text=text)
            if text or state != "visible" or self.confirmed is not None:
                self.errors += 1
            self.calls.append(timeout_ms)
            result = node(locator, state, timeout_ms, text=text)
            self.confirmed = perf_counter_ns()
            return result

        def measured(instance, entry):
            record(instance, entry)
            if get_ident() == self.owner and self.active and entry["op"] == "expect_visible":
                if self.observed is not None or entry.get("detail") != HEADING:
                    self.errors += 1
                self.observed = sample(entry)

        patches.enter_context(patch.object(playwright_cdp, "_VISIBILITY_WINDOWS", self))
        patches.enter_context(patch.object(engine, "expect_visible", visible))
        patches.enter_context(patch.object(engine, "_wait_for_node", staticmethod(wait)))
        patches.enter_context(patch.object(engine, "_record_wait", measured))
