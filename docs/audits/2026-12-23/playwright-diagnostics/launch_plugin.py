"""Change only two launch options for an isolated, disposable pytest project."""

import os
from pathlib import Path
from unittest.mock import patch

from close_probe import install
from playwright.sync_api import BrowserType


def pytest_sessionstart(session):
    folder = Path.cwd()
    arm = os.environ["S8305_ARM"]
    assert arm in {"full-port", "full-pipe", "shell-port", "shell-pipe"}
    install(session, folder)
    if os.environ["S8305_CONFIGURED"] == "1":
        assert arm.endswith("port")
        return
    launch = BrowserType.launch

    def controlled(self, **kwargs):
        assert self.name == "chromium" and kwargs["channel"] == "chromium"
        assert kwargs["headless"] is True
        (arg,) = kwargs["args"]
        assert arg.startswith("--remote-debugging-port=") and int(arg.split("=")[1]) > 0
        if arm.startswith("shell"):
            kwargs.pop("channel")
        if arm.endswith("pipe"):
            kwargs.pop("args")
        return launch(self, **kwargs)

    scope = patch.object(BrowserType, "launch", controlled)
    scope.start()
    session.config.add_cleanup(scope.stop)
