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
def observe(folder, mode=None, *, transition=False):
    assert not transition or (mode is None and __debug__)
    owner = get_ident()
    path = folder / "dashboard-clock.json"
    assert not path.exists()
    goto, emit = Page.goto, EvidenceWriter.emit
    stack: list[tuple[object, object, object, object]] = []
    rows, errors = [], []
    page = None
    script = WATCH.read_text(encoding="utf-8")
    assert script.count("const goal = 0;") == 1
    transitions = []
    pending = None
    probe = None

    def navigate(self, url, *args, **kwargs):
        nonlocal page
        if get_ident() != owner or not stack:
            return goto(self, url, *args, **kwargs)
        step = stack[-1][1]
        if (url == LOGIN and step == "s1") or (url == DASHBOARD and step in ("s7", "s8", "s9")):
            page = self
            # 1.62 removes the init script from future documents on exit.
            # The observer already running inside this document lives until read.
            source = script
            if transition and url == DASHBOARD:
                goal = 2 if stack[-1][0] == "banquets.ru.core-460" else 1
                source = script.replace("const goal = 0;", f"const goal = {goal};")
            with self.add_init_script(script=source):
                return goto(self, url, *args, **kwargs)
        return goto(self, url, *args, **kwargs)

    def send(self, kind, *args, **kwargs):
        nonlocal page, pending
        stamp = perf_counter_ns() if transition and kind in ("step.start", "step.end") else 0
        event = emit(self, kind, *args, **kwargs)
        if get_ident() != owner or kind not in ("step.start", "step.end"):
            return event
        data = event.payload
        key = (data.get("case_id"), data.get("step"), data.get("proof_id"), data.get("attempt_id"))
        case, step, _, _ = key
        special = case in ("banquets.ru.core-455", "banquets.ru.core-460")
        menu = "s10" if special else "s8"
        following = "s11" if special else "s9"
        if kind == "step.start":
            if transition and step == menu:
                if pending is not None:
                    errors.append(event.seq)
                pending = (key, event.seq, stamp)
            stack.append(key)
            if probe is not None:
                probe.start(event.seq, data, page)
            if step == "s1":
                page = None
            return event
        if not stack or stack.pop() != key:
            errors.append(event.seq)
            if probe is not None:
                probe.abort()
            return event
        if step not in ("s6", following if transition else menu) or data.get("status") != "ok":
            if probe is not None:
                probe.abort()
            return event
        # The step, its fingerprint and its status are already committed.
        # Discard malformed page data without exporting it or retrying.
        try:
            assert page is not None and isinstance(case, str)
            delayed = transition and step == following
            start = perf_counter_ns()
            values = page.evaluate("() => window.__testenceDashboard371?.()")
            elapsed = perf_counter_ns() - start
            if probe is not None and step == "s6":
                probe.finish(event.seq, start)
            if (
                type(values) is list
                and len(values) == (8 if delayed else 6)
                and all(type(v) in (float, int) and 0 <= v < 1e8 for v in values)
            ):
                seq = event.seq
                if delayed:
                    assert pending is not None
                    origin, opened, since = pending
                    assert origin == (case, menu, key[2], key[3]) and event.seq == opened + 3
                    seq = opened + 1
                    # Preserve the original menu step.end key and DOM timestamps.
                    # The extra round trip is now outside both measured steps.
                    transitions.append(
                        [seq, event.seq, stamp - since, start - stamp, *values[3:5], *values[6:]]
                    )
                    pending = None
                rows.append([seq, int(case.rsplit("-", 1)[1]), elapsed, *values[:6]])
            else:
                errors.append(event.seq)
        except Exception:
            errors.append(event.seq)
        finally:
            if probe is not None:
                probe.abort()
        page = None
        return event

    with ExitStack() as patches:
        patches.enter_context(patch.object(Page, "goto", navigate))
        patches.enter_context(patch.object(EvidenceWriter, "emit", send))
        if mode is not None:
            from dashboard_windows import HeadingWindows

            probe = HeadingWindows(mode)
            probe.install(patches)
        try:
            yield
        finally:
            if transition:
                with (folder / "transition-clock.json").open("x", encoding="utf-8") as file:
                    json.dump(
                        dict(
                            run=folder.name,
                            rows=transitions,
                            errors=errors,
                            pending=len(stack) + int(pending is not None),
                        ),
                        file,
                        allow_nan=False,
                    )
            if probe is not None:
                with (folder / "visibility-clock.json").open("x", encoding="utf-8") as file:
                    json.dump(
                        dict(
                            run=folder.name,
                            mode=mode,
                            windows=probe.schedule,
                            rows=probe.rows,
                            pending=probe.errors + int(probe.current is not None),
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


def install(session, folder, mode=None, *, transition=False):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, mode, transition=transition))
