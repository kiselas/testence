"""One serial pairedcss run only. Never dispatch a UI action or change a wait."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import get_ident
from time import perf_counter_ns
from unittest.mock import patch

from playwright.sync_api import Page

from testence.evidence import EvidenceWriter

WATCH = Path(__file__).with_name("dashboard_watch.js")
LOGIN = "http://127.0.0.1:15158/login"
DASHBOARD = "http://127.0.0.1:15166/dashboard"


@contextmanager
def observe(folder):
    owner = get_ident()
    path = folder / "dashboard-clock.json"
    assert not path.exists()
    goto, emit = Page.goto, EvidenceWriter.emit
    stack, rows, errors = [], [], []
    page = None
    script = WATCH.read_text(encoding="utf-8")

    def navigate(self, url, *args, **kwargs):
        nonlocal page
        if get_ident() != owner or not stack:
            return goto(self, url, *args, **kwargs)
        step = stack[-1][1]
        if (url == LOGIN and step == "s1") or (url == DASHBOARD and step in ("s7", "s8", "s9")):
            page = self
            # 1.62 removes the init script from future documents on exit.
            # The observer already running inside this document lives until read.
            with self.add_init_script(script=script):
                return goto(self, url, *args, **kwargs)
        return goto(self, url, *args, **kwargs)

    def send(self, kind, *args, **kwargs):
        nonlocal page
        event = emit(self, kind, *args, **kwargs)
        if get_ident() != owner or kind not in ("step.start", "step.end"):
            return event
        data = event.payload
        key = (data.get("case_id"), data.get("step"), data.get("proof_id"))
        case, step, _ = key
        if kind == "step.start":
            stack.append(key)
            if step == "s1":
                page = None
            return event
        if not stack or stack.pop() != key:
            errors.append(event.seq)
            return event
        menu = "s10" if case in ("banquets.ru.core-455", "banquets.ru.core-460") else "s8"
        if step not in ("s6", menu) or data.get("status") != "ok":
            return event
        # The step, its fingerprint and its status are already committed.
        # Discard malformed page data without exporting it or retrying.
        try:
            start = perf_counter_ns()
            values = page.evaluate("() => window.__testenceDashboard371?.()")
            elapsed = perf_counter_ns() - start
            if (
                type(values) is list
                and len(values) == 6
                and all(type(v) in (float, int) and 0 <= v < 1e8 for v in values)
            ):
                rows.append([event.seq, int(case.rsplit("-", 1)[1]), elapsed, *values])
            else:
                errors.append(event.seq)
        except Exception:
            errors.append(event.seq)
        page = None
        return event

    with patch.object(Page, "goto", navigate), patch.object(EvidenceWriter, "emit", send):
        try:
            yield
        finally:
            with path.open("x", encoding="utf-8") as file:
                json.dump(
                    dict(run=folder.name, rows=rows, errors=errors, pending=len(stack)),
                    file,
                    allow_nan=False,
                )


def install(session, folder):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder))
