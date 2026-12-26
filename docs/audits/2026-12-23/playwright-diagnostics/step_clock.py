"""Audit one synchronous worker. No command arguments or results are stored."""

import json
from contextlib import ExitStack, contextmanager
from threading import get_ident
from time import perf_counter_ns
from unittest.mock import patch

from playwright._impl._sync_base import EventInfo, SyncBase
from playwright.sync_api import Browser, BrowserContext, BrowserType

from testence.api import ApiClient
from testence.evidence import EvidenceWriter

KINDS = {
    "launch",
    "close",
    "context",
    "cookies",
    "route",
    "page",
    "db",
    "api",
    "other",
    "goto",
    "reload",
    "evaluate",
    "click",
    "tap",
    "press",
    "fill",
    "wait_for",
    "wait_for_function",
    "wait_for_timeout",
    "inner_text",
    "is_visible",
    "count",
    "text_content",
    "query_selector_all",
    "wait_for_load_state",
    "_expect",
    "screenshot",
    "pdf",
    "input_value",
}
MORE = {
    "event",
    "writer",
    "assertion",
    "send",
    "set_viewport_size",
    "bounding_box",
    "get_attribute",
    "body",
    "json",
    "evaluate_all",
    "scroll_into_view_if_needed",
    "all_inner_texts",
    "all_text_contents",
    "unroute",
}
ALL_KINDS = KINDS | MORE


@contextmanager
def observe(folder, manager, *, detail=False):
    output = folder / "step-clock.json"
    assert not output.exists()
    owner = get_ident()
    allowed = ALL_KINDS if detail else KINDS
    active = []
    rows = []
    outside = {}
    send = EvidenceWriter.emit
    busy = False

    def emit(self, kind, *args, **kwargs):
        now = perf_counter_ns()
        event = send(self, kind, *args, **kwargs)
        if detail and not busy and get_ident() == owner:
            # Child start and end writes are outside its DSL duration.
            parent = active[:-1] if kind == "step.end" else active
            if parent:
                entry = parent[-1]["costs"].setdefault("writer", [0, 0, 0])
                entry[0] += 1
                entry[1] += perf_counter_ns() - now
        if kind in {"step.start", "step.end"}:
            assert get_ident() == owner and not busy
            address = (event.payload["proof_id"], event.payload["step"])
            if kind == "step.start":
                assert event.payload["depth"] == len(active)
                active.append(
                    dict(key=address, children=0, ns=0, costs={}, start=perf_counter_ns())
                )
            else:
                frame = active.pop()
                assert frame["key"] == address and event.payload["depth"] == len(active)
                assert event.payload["children"] == frame["children"]
                elapsed = now - frame["start"]
                if active:
                    active[-1]["ns"] += elapsed
                    active[-1]["children"] += 1
                rows.append([event.seq, elapsed, elapsed - frame["ns"], frame["costs"]])
        return event

    def wrap(original, label):
        def measured(*args, **kwargs):
            nonlocal busy
            external = detail and label in {"db", "api"} and not active
            if busy or not (active or external) or get_ident() != owner:
                return original(*args, **kwargs)
            if label is None:
                code = getattr(args[1], "cr_code", None) if len(args) > 1 else None
                op = getattr(code, "co_name", None)
                if detail and op and op.startswith(("to_", "not_to_")):
                    op = "assertion"
                key = (
                    op
                    if op in allowed
                    and op
                    not in {"launch", "close", "context", "cookies", "route", "page", "api", "db"}
                    else "other"
                )
            else:
                key = label
            target = outside if external else active[-1]["costs"]
            entry = target.setdefault(key, [0, 0, 0])
            entry[0] += 1
            busy = True
            start = perf_counter_ns()
            try:
                return original(*args, **kwargs)
            except BaseException:
                entry[2] += 1
                raise
            finally:
                entry[1] += perf_counter_ns() - start
                busy = False

        return measured

    with ExitStack() as stack:
        stack.enter_context(patch.object(EvidenceWriter, "emit", emit))
        if detail:
            stack.enter_context(
                patch.object(EventInfo, "value", property(wrap(EventInfo.value.fget, "event")))
            )
        for cls, method, label in (
            (BrowserType, "launch", "launch"),
            (Browser, "new_context", "context"),
            (BrowserContext, "new_page", "page"),
            (BrowserContext, "cookies", "cookies"),
            (BrowserContext, "route", "route"),
            (Browser, "close", "close"),
            (manager, "_query", "db"),
            (ApiClient, "request", "api"),
            (SyncBase, "_sync", None),
        ):
            stack.enter_context(patch.object(cls, method, wrap(getattr(cls, method), label)))
        try:
            yield
        finally:
            with output.open("x", encoding="utf-8") as file:
                json.dump(rows, file)
            if detail:
                with (folder / "outside-clock.json").open("x", encoding="utf-8") as file:
                    json.dump(outside, file)
            assert not active and not busy


def install(session, folder, stand, *, detail=False):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, stand.Manager, detail=detail))
