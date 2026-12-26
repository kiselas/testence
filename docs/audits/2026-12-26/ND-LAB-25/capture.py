"""Passive transport and evidence timestamps for the single-worker save case."""

import gc
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from playwright._impl._connection import Connection
from playwright._impl._transport import PipeTransport

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-24"))
import browser  # noqa: E402


def clock():
    return time.perf_counter_ns() / 1e6


def capture(root, label, size, control, wire):
    path = root / label
    stamps, collections, steps = {}, [], []
    injected = None
    send, dispatch = PipeTransport.send, Connection.dispatch
    lab = browser.cycle.form
    render = lab.form
    extra = control

    posts = {}

    class Server(lab.LoopbackHTTPServer):
        def __init__(self, address, handler):
            class Observer(handler):
                def parse_request(self):
                    self.line = clock()
                    return super().parse_request()

                def do_POST(self):  # noqa: N802
                    case = self.path[6:]
                    assert case not in posts
                    entry = clock()
                    super().do_POST()
                    posts[case] = [self.line, entry, clock()]

            super().__init__(address, Observer)

    def markup(*args):
        nonlocal extra
        data = render(*args)
        if extra:
            extra = False
            target = b'document.querySelector("#result").textContent=row.receipt;'
            assert data.count(target) == 1
            data = data.replace(target, b"await new Promise(done=>setTimeout(done,150));" + target)
        return data

    def start(transport, message):
        nonlocal injected
        key = message["id"]
        assert key not in stamps
        row = stamps[key] = [key, message["method"], clock()]
        if control and injected is None and message["method"] == "click":
            injected = key
            time.sleep(0.06)
        result = send(transport, message)
        row.append(clock())
        return result

    def finish(connection, message):
        row = stamps.get(message.get("id"))
        if row is not None:
            row.append(clock())
        return dispatch(connection, message)

    def gc_event(phase, info):
        collections.append([clock(), phase, info["generation"]])

    class Meter(browser.cycle.EvidenceWriter):
        def emit(self, kind, *args, **kwargs):
            before = clock()
            event = super().emit(kind, *args, **kwargs)
            if kind in ("step.start", "step.end"):
                steps.append([event.test, event.payload["step"], kind, before, clock()])
            return event

    env = {
        "LAB25_WIRE": "1" if wire else "0",
        "LAB25_TRACE": str(path / "driver.json"),
        "LAB25_CONTROL": "1" if control else "0",
        "NODE_OPTIONS": os.getenv("NODE_OPTIONS", "")
        + f' --require="{(HERE / "meter.cjs").as_posix()}"',
    }
    tables = browser.prepare(root)
    with (
        patch.dict(os.environ, env),
        patch.object(PipeTransport, "send", start),
        patch.object(Connection, "dispatch", finish),
        patch.object(browser.cycle, "EvidenceWriter", Meter),
        patch.object(lab, "form", markup),
        patch.object(lab, "LoopbackHTTPServer", Server if wire else lab.LoopbackHTTPServer),
    ):
        gc.callbacks.append(gc_event)
        try:
            browser.measure(path, tables, size, False)
        finally:
            gc.callbacks.remove(gc_event)
    data = dict(calls=list(stamps.values()), steps=steps, gc=collections, injected=injected)
    data["posts"] = posts
    with (path / "python.json").open("x", encoding="utf-8") as file:
        json.dump(data, file)
    print(label, len(stamps), len(steps), len(collections))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    size = int(sys.argv[3])
    assert size in (2, 100)
    assert sys.argv[4:] in ([], ["--control"], ["--wire"])
    capture(root, sys.argv[2], size, "--control" in sys.argv, "--wire" in sys.argv)
