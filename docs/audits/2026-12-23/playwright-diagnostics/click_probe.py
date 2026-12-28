"""Join one Testence click to one Playwright frame call without exporting its target."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from playwright._impl import _transport
from playwright._impl._connection import Connection

from testence.engine.playwright_cdp import PlaywrightCdpEngine


@contextmanager
def observe(folder, *, seek=None, scope="fixture"):
    watch = Path(__file__).with_name("click_watch.mjs").resolve().as_uri()
    env = _transport.get_driver_env
    send = Connection._send_message_to_server
    action = PlaywrightCdpEngine.click
    calls = []
    active: list[list[int]] = []
    output = folder / "click-driver.json"

    def config():
        values = dict(env())
        before = values.get("NODE_OPTIONS", "")
        if (
            before
            and before
            != "--import=" + Path(__file__).with_name("close_watch.mjs").resolve().as_uri()
        ):
            raise ValueError("Unexpected driver options")
        if output.exists():
            raise ValueError("Expected one fresh driver")
        values.pop("S8435_MODE", None)
        values.pop("S8435_SCOPE", None)
        if seek is not None:
            if seek not in ("native", "denser") or scope not in ("fixture", "dashboard"):
                raise ValueError("Invalid seek experiment")
            values = dict(values, S8435_MODE=seek, S8435_SCOPE=scope)
        return dict(
            values, NODE_OPTIONS=(before + " --import=" + watch).strip(), S8310_REPORT=str(output)
        )

    def message(self, obj, method, *args, **kwargs):
        result = send(self, obj, method, *args, **kwargs)
        if active and method == "click":
            active[-1].append(result.id)
        return result

    def click(self, target, *, fast=False):
        ids: list[int] = []
        active.append(ids)
        start = perf_counter_ns()
        ok = False
        try:
            result = action(self, target, fast=fast)
            ok = True
            return result
        finally:
            calls.append(dict(ids=ids, ns=perf_counter_ns() - start, ok=ok, fast=fast))
            active.pop()

    with ExitStack() as stack:
        stack.enter_context(patch.object(_transport, "get_driver_env", config))
        stack.enter_context(patch.object(Connection, "_send_message_to_server", message))
        stack.enter_context(patch.object(PlaywrightCdpEngine, "click", click))
        try:
            yield
        finally:
            with (folder / "click-host.json").open("x", encoding="utf-8") as file:
                json.dump(calls, file)


def install(session, folder, *, seek=None):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, seek=seek, scope="dashboard"))
