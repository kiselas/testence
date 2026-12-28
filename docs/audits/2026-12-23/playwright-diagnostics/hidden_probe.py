"""Join the IDs of hidden waits in the existing step clock. No extra page reads."""

import json
from threading import get_ident
from unittest.mock import patch
from uuid import uuid4

from playwright._impl import _transport
from playwright._impl._connection import Connection
from poll_probe import driver_env


class HiddenCalls:
    def __init__(self, stack, folder, frames):
        self.session = uuid4().hex
        self.configured = False
        self.pending: dict[tuple[str, str], list[list[int]]] = {}
        self.errors = 0
        self.rows = []
        self.path = folder / "hidden-host.json"
        driver = folder / "hidden-driver.json"
        if self.path.exists() or driver.exists():
            raise ValueError("Expected new hidden receipts")
        owner = get_ident()
        env = _transport.get_driver_env
        send = Connection._send_message_to_server

        def configure():
            if self.configured:
                raise ValueError("Expected one driver")
            self.configured = True
            return driver_env(env(), driver, self.session, "hidden")

        def message(connection, obj, method, params, timeout, *args, **kwargs):
            result = send(connection, obj, method, params, timeout, *args, **kwargs)
            if method == "waitForSelector" and params.get("state") == "hidden":
                if get_ident() != owner or not frames or params.get("strict") is not True:
                    self.errors += 1
                else:
                    frame = frames[-1]
                    calls = self.pending.setdefault(frame["key"], [])
                    calls.append([len(frame["waits"]), result.id, timeout])
            return result

        stack.enter_context(patch.object(_transport, "get_driver_env", configure))
        stack.enter_context(patch.object(Connection, "_send_message_to_server", message))

    def after(self, event, frame):
        calls = self.pending.pop(frame["key"], [])
        if (event.payload.get("operation") or {}).get("method") == "expect_hidden":
            if not calls or len(calls) != len(frame["waits"]):
                self.errors += 1
            self.rows.append([event.seq, calls])
        elif calls:
            self.errors += 1

    def write(self, folder, digest):
        with self.path.open("x", encoding="utf-8") as file:
            json.dump(
                dict(
                    run=folder.name,
                    clock=digest,
                    session=self.session,
                    configured=self.configured,
                    errors=self.errors,
                    pending=len(self.pending),
                    rows=self.rows,
                ),
                file,
                allow_nan=False,
            )
