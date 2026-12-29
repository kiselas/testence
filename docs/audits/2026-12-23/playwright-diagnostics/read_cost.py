"""Laboratory exact text and a fresh diagnostic in the same selector resolution."""

import json
import re
import time
from contextlib import contextmanager
from importlib.metadata import version

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.dsl.steps import Actions
from testence.engine import outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine, _late_confirmation
from testence.engine.playwright_wait import is_scan_css, visible_only
from testence.engine.rendered_text import text_collection

# One synchronous evaluation in the isolated selector world. The native
# matcher can pick a later node. Diagnostics describe the first unfiltered
# target in both arms. Never serialize a value into the page DOM.
SELECTOR_TEMPLATE = """(() => {
    let first, matches, single;
    function clear() { first = matches = single = undefined; }
    function queryAll(root, token) {
        if (token === 'start') {
            clear();
            matches = [];
            queueMicrotask(clear);
            return [];
        }
        if (token === 'candidate') {
            if (first === undefined) first = __CANDIDATE__;
            return [root];
        }
        if (token === 'matched') {
            matches.push(root);
            return [];
        }
        if (token === 'ambiguous') {
            const nodes = matches;
            matches = undefined;
            if (nodes.length === 1) {
                single = nodes[0];
                return [];
            }
            first = undefined;
            return nodes;
        }
        if (token === 'one') {
            const node = single;
            single = undefined;
            return node ? [node] : [];
        }
        if (token !== 'receipt' || !first || !root.isConnected)
            throw Error('Invalid diagnostic sample');
        const carrier = document.createElement('span');
        carrier.setAttribute('data-read', __RECEIPT__);
        first = undefined;
        return [carrier];
    }
    return {queryAll, query(root, token) { return queryAll(root, token)[0] || null; }};
})()"""

SELECTOR = SELECTOR_TEMPLATE.replace(
    "__CANDIDATE__", f"({PlaywrightCdpEngine._CURRENT_FINGERPRINT})(root)"
).replace("__RECEIPT__", "JSON.stringify(first)")

TEXT = r"(?:dd|h[1-3]|p|span|strong|li|legend|output|time)(?:[.#][A-Za-z_][A-Za-z0-9_-]*)?"
SIMPLE = re.compile(rf"(?:[.#]?[A-Za-z_][A-Za-z0-9_-]* )*{TEXT}")
TAG = re.compile(TEXT)


def allowed(css):
    if SIMPLE.fullmatch(css):
        return True
    row = outcome_snapshot._LIST.fullmatch(css)
    return bool(row and row[3] and TAG.fullmatch(row[3]) and ">>" not in css)


def build(scope, locator, target, text):
    matcher = re.compile(rf"^\s*{re.escape(text)}\s*$")
    seen = locator.locator("lab_joint=candidate").filter(has_text=matcher)
    collection = text_collection(scope, target, seen, text, True)
    if collection is None:
        raise RuntimeError("Unexpected text path")
    # Duplicates, even hidden ones, reach the native strict operation intact.
    # Only the single result is subject to Playwright's visibility filter.
    one = visible_only(scope.locator("lab_joint=one")).locator("lab_joint=receipt")
    return (
        scope.locator("lab_joint=start")
        .or_(collection.locator("lab_joint=matched"))
        .or_(scope.locator("lab_joint=ambiguous"))
        .or_(one)
    )


class Read:
    def __init__(self, locator):
        self.locator = locator
        self.raw = None

    def wait_for(self, *, state, timeout):
        assert state == "visible" and timeout > 0 and self.raw is None
        self.raw = self.locator.get_attribute("data-read", timeout=timeout)


class Engine(PlaywrightCdpEngine):
    active = None
    combined = False
    selector = SELECTOR

    def start(self):
        if version("playwright") != "1.62.0":
            raise RuntimeError("Requires Playwright 1.62.0")
        super().start()
        self._pw.selectors.register("lab_joint", self.selector, content_script=True)

    def _wait_for_node(self, locator, state, timeout_ms, *, text=False):
        if isinstance(locator, Read):
            assert text
            locator.wait_for(state=state, timeout=timeout_ms)
            return
        return super()._wait_for_node(locator, state, timeout_ms, text=text)

    def expect_text(self, target, text, timeout_ms=None, *, exact=True):
        budget = timeout_ms or self.timeout_ms
        if not (
            self.combined
            and self.active is not None
            and exact
            and self._page is self._scope
            and not self._tracing
            and budget > 0
            and target.kind == "css"
            and target.within is None
            and target.nth is None
        ):
            return super().expect_text(target, text, timeout_ms, exact=exact)
        with self._timed("expect_text", f"{target.describe()} == {text!r}") as record:
            deadline = time.monotonic() + budget / 1000
            try:
                locator = self._locate(target)
                if not allowed(target.value) or not is_scan_css(locator, target.value):
                    raise RuntimeError("Unexpected selector after eligibility check")
                sample = Read(build(self._scope, locator, target, text))
                left = self._remaining_read_budget(deadline, budget, "rendered text")
                self._wait_for_visibility(sample, left, text=True)
                if _late_confirmation(record, budget, deadline, time.monotonic()):
                    raise PlaywrightTimeout("late rendered text")
            except PlaywrightTimeout as exc:
                raise AssertionError(
                    f"expected text {text!r} exactly {target.describe()}, which did not appear"
                ) from exc
            self.active.snapshot = self.decode(sample.raw)

    def decode(self, raw):
        result = json.loads(raw)
        if not self._valid_fingerprint(result):
            raise RuntimeError("Invalid fingerprint")
        return result


class Checks(Actions):
    @contextmanager
    def step(self, intent, target=None, **kwargs):
        op = kwargs.get("_operation")
        previous = self.engine.active
        self.engine.active = None
        try:
            if (
                op
                and op.method == "expect_text"
                and self.fingerprints == "every-green"
                and target.kind == "css"
                and allowed(target.value)
            ):
                self.engine.active = op
            with super().step(intent, target, **kwargs):
                yield
        finally:
            self.engine.active = previous
