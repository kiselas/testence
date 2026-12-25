"""Private manager-side clock for the two real CORE-443 visibility checks."""

import json
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from bundle_plugin import require
from bundle_replay import save
from module_replay import INVITATION, TRIALS

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

SCRIPT = Path(__file__).with_suffix(".js")


def instrument(session, folder, trial):
    import banquet_invitation as invitation
    import owner

    require(trial in TRIALS and folder.name.endswith("-" + trial))
    require([item.nodeid for item in session.items] == [INVITATION])
    require(invitation.PRIMARY == "http://127.0.0.1:15166")
    if trial == "plain":
        return

    options = dict(origin=invitation.PRIMARY, names=invitation.NAMES, trial=trial)
    source = f"({SCRIPT.read_text(encoding='utf-8')})({json.dumps(options)})"
    original_login = owner.login_response
    original_visible = PlaywrightCdpEngine.expect_visible
    targets = [Target("css", value) for value in (invitation.FIRST, invitation.BOTH)]
    pages = []
    measurements = []

    @contextmanager
    def login(page):
        require(not pages)
        pages.append(page)
        page.add_init_script(script=source)
        with original_login(page):
            yield

    def visible(engine, target, timeout_ms=None):
        if target not in targets:
            return original_visible(engine, target, timeout_ms)
        stage = targets.index(target) + 1
        require(stage == len(measurements) + 1 and (timeout_ms or engine.timeout_ms) == 10000)
        (page,) = pages
        start = perf_counter_ns()
        page.evaluate("stage => window.__s8296.begin(stage)", stage)
        entered = perf_counter_ns()
        ok = False
        try:
            original_visible(engine, target, timeout_ms)
            ok = True
        finally:
            ended = perf_counter_ns()
            events = page.evaluate("args => window.__s8296.end(args)", [stage, ok])
            after = perf_counter_ns()
            measurements.append([entered - start, ended - entered, after - ended])
            if stage == 2:
                save(folder / "presence.json", dict(events=events, calls=measurements))

    for obj, name, replacement in (
        (owner, "login_response", login),
        (PlaywrightCdpEngine, "expect_visible", visible),
    ):
        handle = patch.object(obj, name, replacement)
        handle.start()
        session.config.add_cleanup(handle.stop)
