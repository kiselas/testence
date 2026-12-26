"""One serial pairedcss run. An explicit experiment can vary the early read windows."""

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
def observe(folder, mode=None):
    owner = get_ident()
    path = folder / "dashboard-clock.json"
    assert not path.exists()
    goto, emit = Page.goto, EvidenceWriter.emit
    stack, rows, errors = [], [], []
    page = None
    script = WATCH.read_text(encoding="utf-8")
    pending, probes = [], []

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
        if mode and step == "s6":
            if len(pending) == 1:
                probes.append([event.seq, *pending.pop()])
            else:
                errors.append(event.seq)
                pending.clear()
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

    with ExitStack() as patches:
        patches.enter_context(patch.object(Page, "goto", navigate))
        patches.enter_context(patch.object(EvidenceWriter, "emit", send))
        if mode is not None:
            from testence.engine import playwright_cdp, playwright_wait
            from testence.timing_visibility import sample

            engine = playwright_cdp.PlaywrightCdpEngine
            original = engine._record_wait
            schedule = playwright_cdp._VISIBILITY_WINDOWS
            assert mode in ("split", "joined") and playwright_wait._driver_version == "1.62.0"
            assert schedule == (100,) * 3 + (250,) * 6 + (2450,) * 3
            if mode == "joined":
                schedule = (100, 200, *schedule[3:])

            def record(self, entry):
                original(self, entry)
                if (
                    get_ident() == owner
                    and stack
                    and stack[-1][1] == "s6"
                    and entry["op"] == "expect_visible"
                ):
                    if value := sample(entry):
                        pending.append(value)
                    else:
                        errors.append(-1)

            patches.enter_context(patch.object(playwright_cdp, "_VISIBILITY_WINDOWS", schedule))
            patches.enter_context(patch.object(engine, "_record_wait", record))
        try:
            yield
        finally:
            if mode is not None:
                with (folder / "visibility-clock.json").open("x", encoding="utf-8") as file:
                    json.dump(
                        dict(
                            run=folder.name,
                            mode=mode,
                            windows=schedule,
                            rows=probes,
                            pending=len(pending),
                        ),
                        file,
                        allow_nan=False,
                    )
            with path.open("x", encoding="utf-8") as file:
                json.dump(
                    dict(run=folder.name, rows=rows, errors=errors, pending=len(stack)),
                    file,
                    allow_nan=False,
                )


def install(session, folder, mode=None):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, mode))
