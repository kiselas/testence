"""Local pairedcss instrumentation. Store durations only. Never retry an action."""

import json
from pathlib import Path
from threading import get_ident
from time import perf_counter_ns
from unittest.mock import patch
from weakref import WeakSet

from dashboard_clock import DASHBOARD
from hidden_contract import TEXT
from playwright.sync_api import Page


def sample(raw):
    if type(raw) is list and len(raw) == 3:
        click, close, reason = raw
        if (
            type(click) in (float, int)
            and type(close) in (float, int)
            and 0 <= close <= click < 60000
            and type(reason) is int
            and reason in (1, 2)
        ):
            return round(click * 1e6), round(close * 1e6), reason
    raise ValueError("Missing or invalid dialog marks")


class SaveClock:
    def __init__(self, stack):
        goto = Page.goto
        script = Path(__file__).with_name("save_watch.js").read_text(encoding="utf-8")
        installed: WeakSet[Page] = WeakSet()
        thread = get_ident()
        self.page = None
        self.rows = []
        self.errors = []

        def navigate(page, url, *args, **kwargs):
            if get_ident() == thread and url == DASHBOARD:
                self.page = page
                if page not in installed:
                    # Keep the listener for manager reloads, including CORE-465.
                    page.add_init_script(script=script)
                    installed.add(page)
            return goto(page, url, *args, **kwargs)

        stack.enter_context(patch.object(Page, "goto", navigate))

    def after(self, event, end):
        data = event.payload
        if (data.get("case_id"), data.get("step")) not in TEXT:
            return
        try:
            if (
                self.page is None
                or data["status"] != "ok"
                or data["operation"]["method"] != "expect_text"
            ):
                raise ValueError("Unconfirmed text")
            before = perf_counter_ns()
            values = self.page.evaluate("() => window.__testenceSave523?.()")
            after = perf_counter_ns()
            self.rows.append([event.seq, before - end, after - end, *sample(values)])
        except Exception:
            # Leave the product verdict intact. The timing report rejects the whole arm.
            self.errors.append(event.seq)

    def write(self, folder, digest):
        with (folder / "save-clock.json").open("x", encoding="utf-8") as file:
            json.dump(
                dict(run=folder.name, clock=digest, rows=self.rows, errors=self.errors),
                file,
                allow_nan=False,
            )
