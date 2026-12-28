"""Private serial pairedcss probe. No extra driver calls between the three dish clicks."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import get_ident
from unittest.mock import patch

from dashboard_clock import DASHBOARD
from playwright.sync_api import Page

from testence.evidence import EvidenceWriter

WATCH = Path(__file__).with_name("catalog_watch.js")
CASES = {f"banquets.ru.core-{n}": n for n in range(442, 466) if n != 460}


def slots(number):
    shift = 2 if number == 455 else 0
    return tuple(f"s{i + shift}" for i in (7, 10, 11, 12, 17, 23))


def valid(values):
    if (
        type(values) is not list
        or len(values) != 7
        or not all(type(t) in (float, int) and 0 <= t < 1e8 for t in values)
    ):
        return False
    opened, start, end, dom, title, down, hit = values
    return opened <= start <= end <= dom <= down <= hit and opened <= title <= down


@contextmanager
def observe(folder):
    owner = get_ident()
    path = folder / "catalog-clock.json"
    assert not path.exists()
    goto, emit = Page.goto, EvidenceWriter.emit
    stack: list[tuple[str, str, str, str]] = []
    rows, errors = [], []
    active = None
    script = WATCH.read_text(encoding="utf-8")

    def navigate(self, url, *args, **kwargs):
        nonlocal active
        if get_ident() == owner and stack and url == DASHBOARD:
            case, proof, attempt, step = stack[-1]
            if case in CASES and step == slots(CASES[case])[0]:
                if active is not None:
                    errors.append(0)
                active = (case, proof, attempt, self)
                with self.add_init_script(script=script):
                    return goto(self, url, *args, **kwargs)
        return goto(self, url, *args, **kwargs)

    def send(self, kind, *args, **kwargs):
        nonlocal active
        event = emit(self, kind, *args, **kwargs)
        if get_ident() != owner or kind not in ("step.start", "step.end"):
            return event
        data = event.payload
        if not all(
            isinstance(data.get(k), str) for k in ("case_id", "proof_id", "attempt_id", "step")
        ):
            errors.append(event.seq)
            return event
        key = (data["case_id"], data["proof_id"], data["attempt_id"], data["step"])
        if kind == "step.start":
            stack.append(key)
            return event
        case, _, _, step = key
        if not stack or stack.pop() != key:
            errors.append(event.seq)
        elif case in CASES and step == slots(CASES[case])[-1]:
            # Already committed. Diagnostics never change or retry the action.
            try:
                if active is None or active[:3] != key[:3] or data.get("status") != "ok":
                    errors.append(event.seq)
                else:
                    values = active[3].evaluate("() => window.__testenceCatalog422?.()")
                    if valid(values):
                        rows.append([event.seq, CASES[case], *values])
                    else:
                        errors.append(event.seq)
            except Exception:
                errors.append(event.seq)
            finally:
                active = None
        return event

    with patch.object(Page, "goto", navigate), patch.object(EvidenceWriter, "emit", send):
        try:
            yield
        finally:
            with path.open("x", encoding="utf-8") as file:
                json.dump(
                    dict(
                        run=folder.name,
                        rows=rows,
                        errors=errors,
                        pending=len(stack) + int(active is not None),
                    ),
                    file,
                    allow_nan=False,
                )


def install(session, folder):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder))
