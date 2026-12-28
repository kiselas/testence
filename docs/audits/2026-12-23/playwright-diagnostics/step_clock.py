"""Audit one synchronous worker. No command arguments or results are stored."""

import json
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from inspect import getattr_static
from threading import get_ident
from time import perf_counter_ns
from typing import TypedDict
from unittest.mock import patch

from playwright._impl._sync_base import EventInfo, SyncBase
from playwright.sync_api import Browser, BrowserContext, BrowserType
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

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
WRAPPED = {"launch", "close", "context", "cookies", "route", "page", "api", "db", "event"}


class Frame(TypedDict):
    key: tuple[str, str]
    children: int
    ns: int
    costs: dict[str, list[int]]
    events: dict[str, list[int]]
    waits: list[tuple[int, int, str]]
    start: int


def _readiness(info):
    """A pending future can include dispatcher latency as well as application work."""
    try:
        done = info.is_done()
    except Exception:
        return "unknown"
    return "ready" if done is True else "pending" if done is False else "unknown"


def event_totals(folder, rows):
    """Validate the sidecar before reporting any timing. Each span counts once."""
    data = json.loads((folder / "event-clock.json").read_bytes())
    clock = (folder / "step-clock.json").read_bytes()
    if json.loads(clock) != rows:
        raise ValueError("step clock changed while reading")
    digest = sha256(clock).hexdigest()
    if not isinstance(data, dict) or set(data) != {"clock", "events"} or data["clock"] != digest:
        raise ValueError("unmatched event clock")
    parts = data["events"]
    if not isinstance(parts, list):
        raise ValueError("invalid event clock")
    expected = [(seq, costs["event"]) for seq, _, _, costs in rows if "event" in costs]
    totals = {state: [0, 0, 0] for state in ("ready", "pending", "unknown")}
    for (seq, event), part in zip(expected, parts, strict=True):
        if (
            not isinstance(part, list)
            or len(part) != 2
            or type(part[0]) is not int
            or part[0] != seq
            or not isinstance(part[1], dict)
            or not part[1]
            or not part[1].keys() <= totals.keys()
        ):
            raise ValueError("invalid event clock position")
        observed = [0, 0, 0]
        for state, sample in part[1].items():
            if (
                not isinstance(sample, list)
                or len(sample) != 3
                or not all(type(v) is int for v in sample)
                or sample[0] <= 0
                or sample[1] < 0
                or not 0 <= sample[2] <= sample[0]
            ):
                raise ValueError("invalid event clock sample")
            for index, value in enumerate(sample):
                totals[state][index] += value
                observed[index] += value
        if observed != event:
            raise ValueError("event breakdown disagrees with step clock")
    return totals


@contextmanager
def observe(folder, manager, *, detail=False, saves=False, polls=False):
    output = folder / "step-clock.json"
    assert not output.exists()
    owner = get_ident()
    allowed = ALL_KINDS if detail else KINDS
    active: list[Frame] = []
    rows = []
    starts = []
    events = []
    waits = []
    outside: dict[str, list[int]] = {}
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
                    Frame(
                        key=address,
                        children=0,
                        ns=0,
                        costs={},
                        events={},
                        waits=[],
                        start=perf_counter_ns(),
                    )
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
                if detail:
                    starts.append(frame["start"])
                if frame["events"]:
                    events.append([event.seq, frame["events"]])
                if frame["waits"]:
                    waits.append([event.seq, frame["waits"]])
                if save_clock is not None:
                    save_clock.after(event, now)
                if hidden_calls is not None:
                    hidden_calls.after(event, frame)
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
                key = op if op in allowed and op not in WRAPPED else "other"
            else:
                key = label
            target = outside if external else active[-1]["costs"]
            entry = target.setdefault(key, [0, 0, 0])
            entry[0] += 1
            busy = True
            state = _readiness(args[0]) if label == "event" else None
            failed = 0
            outcome = "ok"
            start = perf_counter_ns()
            try:
                return original(*args, **kwargs)
            except BaseException as exc:
                failed = 1
                entry[2] += 1
                if detail and key == "wait_for":
                    outcome = "timeout" if isinstance(exc, PlaywrightTimeoutError) else "error"
                raise
            finally:
                elapsed = perf_counter_ns() - start
                entry[1] += elapsed
                busy = False
                if detail and key == "wait_for":
                    frame = active[-1]
                    frame["waits"].append((start - frame["start"], elapsed, outcome))
                if state is not None:
                    sample = active[-1]["events"].setdefault(state, [0, 0, 0])
                    sample[0] += 1
                    sample[1] += elapsed
                    sample[2] += failed

        return measured

    with ExitStack() as stack:
        save_clock = None
        hidden_calls = None
        if polls:
            from hidden_probe import HiddenCalls

            assert detail and saves
            hidden_calls = HiddenCalls(stack, folder, active)
        if saves:
            from save_clock import SaveClock

            assert detail and not (folder / "save-clock.json").exists()
            save_clock = SaveClock(stack)
        stack.enter_context(patch.object(EvidenceWriter, "emit", emit))
        if detail:
            value = getattr_static(EventInfo, "value")
            if not isinstance(value, property) or value.fget is None:
                raise RuntimeError("unsupported Playwright EventInfo.value")
            stack.enter_context(
                patch.object(EventInfo, "value", property(wrap(value.fget, "event")))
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
                digest = sha256(output.read_bytes()).hexdigest()
                if save_clock is not None:
                    save_clock.write(folder, digest)
                if hidden_calls is not None:
                    hidden_calls.write(folder, digest)
                # Completion order can differ from start order for wrappers.
                # Reuse the existing clock. No extra sample on the action path.
                origin = min(starts, default=0)
                offsets = [[row[0], t - origin] for row, t in zip(rows, starts, strict=True)]
                with (folder / "step-offsets.json").open("x", encoding="utf-8") as file:
                    json.dump({"run": folder.name, "clock": digest, "starts": offsets}, file)
                with (folder / "native-waits.json").open("x", encoding="utf-8") as file:
                    json.dump({"run": folder.name, "clock": digest, "waits": waits}, file)
                with (folder / "event-clock.json").open("x", encoding="utf-8") as file:
                    json.dump({"clock": digest, "events": events}, file)
            assert not active and not busy


def install(session, folder, stand, *, detail=False, saves=False, polls=False):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, stand.Manager, detail=detail, saves=saves, polls=polls))
