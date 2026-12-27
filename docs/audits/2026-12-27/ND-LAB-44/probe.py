"""An opt-in worker probe for the local order fixture, without extra Playwright calls."""

import json
import os
import time
from pathlib import Path


def install():
    from playwright._impl._connection import Connection
    from playwright._impl._transport import PipeTransport

    worker = os.environ["PYTEST_XDIST_WORKER"]
    assert worker in {"gw0", "gw1", "gw2", "gw3"}
    out = Path(os.environ["LAB44_DIR"])
    os.environ["LAB44_NODE"] = str(out / f"node-{worker}.json")
    os.environ["NODE_OPTIONS"] = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{os.environ["LAB44_METER"]}"'
    )
    send = PipeTransport.send
    dispatch = Connection.dispatch
    pending = {}
    calls = []

    def clock():
        return time.perf_counter_ns() / 1e6

    def begin(transport, message):
        key = message["id"]
        assert key not in pending
        if message["method"] == "click":
            params = message["params"]
            assert params["force"] is False and params["strict"] is True
            assert params["selector"] == 'internal:role=button[name="Save"s]'
            assert set(params) == {"selector", "strict", "force"}
        row = [key, message["method"], clock()]
        pending[key] = row
        calls.append(row)
        result = send(transport, message)
        row.append(clock())
        return result

    def finish(connection, message):
        row = pending.pop(message.get("id"), None)
        if row is not None:
            row.append(clock())
        return dispatch(connection, message)

    PipeTransport.send = begin
    Connection.dispatch = finish
    return (out / f"python-{worker}.json", calls)


capture = install() if os.environ.get("PYTEST_XDIST_WORKER") else None


def pytest_unconfigure(config):
    if capture is not None:
        path, calls = capture
        with path.open("x", encoding="utf-8") as file:
            json.dump({"calls": calls}, file)
