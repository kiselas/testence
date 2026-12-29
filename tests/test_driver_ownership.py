"""A deadline may only adopt the live process of this Playwright session."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence._process import run_owned
from testence.engine.playwright_cdp import PlaywrightCdpEngine, _driver_pid


class Manager:
    def __init__(self):
        connection = SimpleNamespace()
        process = SimpleNamespace(pid=os.getpid() + 1, returncode=None)
        self._client = SimpleNamespace(
            _connection=connection, _transport=SimpleNamespace(_proc=process)
        )
        self._playwright = SimpleNamespace(
            _impl_obj=SimpleNamespace(_connection=connection), stop=self.stop
        )

    def stop(self):
        pytest.fail("discovering a driver must not call stop")


def test_sync_manager_identifies_only_its_own_driver():
    session = Manager()
    assert _driver_pid(session._playwright) == session._client._transport._proc.pid


@pytest.mark.parametrize("part", ["stop", "owner", "connection", "client", "transport", "process"])
def test_missing_or_foreign_session_cannot_supply_a_kill_target(part):
    session = Manager()
    playwright = session._playwright
    if part == "stop":
        playwright.stop = lambda: None
    elif part == "owner":
        session._playwright = Manager()._playwright
    elif part == "connection":
        # Equal fields, different connection. Equality is insufficient.
        session._client._connection = SimpleNamespace()
    elif part == "client":
        session._client = None
    elif part == "transport":
        del session._client._transport
    else:
        session._client._transport._proc = None
    assert _driver_pid(playwright) is None


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize(
    ("pid", "returncode"),
    [(True, None), (0, None), (-1, None), ("23", None), (os.getpid(), None), (23, 0), (23, 1)],
)
def test_invalid_or_exited_driver_cannot_supply_a_kill_target(legacy, pid, returncode):
    session = Manager()
    client = session._client
    if legacy:
        client._connection._transport = client._transport
        del session._client
    client._transport._proc = SimpleNamespace(pid=pid, returncode=returncode)
    assert _driver_pid(session._playwright) is None


def test_killing_an_attached_driver_leaves_the_launchers_live_page_intact():
    # The independent launcher must stay outside the attaching process's registry.
    owner = PlaywrightCdpEngine(headed=False, debug_port=0)
    owner.start()
    try:
        owner.eval_js("window.launcherValue = 41")
        result = run_owned(
            [
                sys.executable,
                "-c",
                """
import sys
from testence.engine.playwright_cdp import PlaywrightCdpEngine, kill_started_engines

client = PlaywrightCdpEngine(cdp_url=sys.argv[1])
client.start()
try:
    assert client.eval_js("window.launcherValue") == 41
    assert kill_started_engines() == 1
    assert client.deadline_killed
finally:
    client.stop()
""",
                owner.browser_manifest()["cdp_endpoint"],
            ],
            cwd=Path(__file__).resolve().parents[1],
            timeout=60,
        )
        assert not result.timed_out and result.returncode == 0, result.stderr
        assert owner.eval_js("++window.launcherValue") == 42
    finally:
        owner.stop()
