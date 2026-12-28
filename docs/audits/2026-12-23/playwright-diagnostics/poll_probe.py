"""Join the native read-only wait to its driver call ID and enclosing DSL step."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import get_ident
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

from playwright._impl import _transport
from playwright._impl._connection import Connection
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from poll_context import sync_step

from testence.engine import playwright_cdp
from testence.evidence import EvidenceWriter


def driver_env(values, driver, session, kind):
    before = values.get("NODE_OPTIONS", "")

    def option(name):
        return "--import=" + Path(__file__).with_name(name + "_watch.mjs").resolve().as_uri()

    if kind not in ("text", "hidden") or before not in (
        "",
        option("close") + " " + option("click"),
    ):
        raise ValueError("Expected one isolated driver with known observers")
    return dict(
        values,
        NODE_OPTIONS=(before + " " + option("poll")).strip(),
        S8375_REPORT=str(driver),
        S8375_SESSION=session,
        S8375_KIND=kind,
    )


@contextmanager
def observe(folder, mode, *, starts=None):
    assert mode in ("split", "paced") and playwright_cdp._EARLY_TEXT_WINDOWS == (15, 85)
    session = uuid4().hex
    host, driver = folder / "poll-host.json", folder / "poll-driver.json"
    assert not host.exists() and not driver.exists()
    env = _transport.get_driver_env
    original = playwright_cdp.wait_text_candidate
    send, emit = Connection._send_message_to_server, EvidenceWriter.emit
    owner = get_ident()
    active: list[list[int]] = []
    frames: list[tuple[tuple, list[list]]] = []
    rows, errors = [], []
    configured = False

    def config():
        nonlocal configured
        if configured:
            raise ValueError("Expected one isolated driver with known observers")
        configured = True
        return driver_env(env(), driver, session, "text")

    def message(self, obj, method, *args, **kwargs):
        result = send(self, obj, method, *args, **kwargs)
        if active and method == "waitForSelector" and get_ident() == owner:
            active[-1].append(result.id)
        return result

    def wait(locator, timeout_ms):
        if not frames or get_ident() != owner:
            return original(locator, timeout_ms)
        ids: list[int] = []
        active.append(ids)
        outcome = "error"
        start = perf_counter_ns()
        try:
            result = original(locator, timeout_ms)
            outcome = "ok"
            return result
        except PlaywrightTimeoutError:
            outcome = "timeout"
            raise
        finally:
            elapsed = perf_counter_ns() - start
            active.pop()
            frames[-1][1].append([timeout_ms, ids, elapsed, outcome])
            if starts is not None:
                starts.append((ids, start))

    def record(self, kind, *args, **kwargs):
        event = emit(self, kind, *args, **kwargs)
        if get_ident() != owner or kind not in ("step.start", "step.end"):
            return event
        data = event.payload
        key = self, data.get("proof_id"), data.get("step")
        if kind == "step.start":
            frames.append((key, []))
        elif not frames or frames[-1][0] != key:
            errors.append(event.seq)
        else:
            _, calls = frames.pop()
            if (data.get("operation") or {}).get("method") == "expect_text" or (
                "operation" not in data and sync_step(data)
            ):
                rows.append([event.seq, calls])
            elif calls:
                errors.append(event.seq)
        return event

    with ExitStack() as stack:
        if mode == "paced":
            stack.enter_context(patch.object(playwright_cdp, "_EARLY_TEXT_WINDOWS", (100,)))
        stack.enter_context(patch.object(_transport, "get_driver_env", config))
        stack.enter_context(patch.object(Connection, "_send_message_to_server", message))
        stack.enter_context(patch.object(playwright_cdp, "wait_text_candidate", wait))
        stack.enter_context(patch.object(EvidenceWriter, "emit", record))
        try:
            yield session
        finally:
            with host.open("x", encoding="utf-8") as file:
                json.dump(
                    dict(
                        run=folder.name,
                        mode=mode,
                        session=session,
                        rows=rows,
                        errors=errors,
                        pending=len(active) + len(frames),
                        configured=configured,
                    ),
                    file,
                    allow_nan=False,
                )


def install(session, folder, mode):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, mode))
