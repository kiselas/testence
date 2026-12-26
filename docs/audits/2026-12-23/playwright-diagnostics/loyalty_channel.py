"""Private ND-058 channel. One guest, one interpreter, no replay after failure."""

import asyncio
import json
import os
import re
import sys
import time
from builtins import BaseExceptionGroup
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

LIMIT = 1024 * 1024
ACTIONS = ("read", "spend", "privacy")


def check(ok):
    if not ok:
        raise ValueError("Invalid local guest exchange")


def unique(items):
    data = dict(items)
    check(len(items) == len(data))
    return data


def encode(value):
    raw = (json.dumps(value, allow_nan=False) + "\n").encode("ascii")
    check(len(raw) <= LIMIT)
    return raw


def decode(raw):
    try:
        check(0 < len(raw) <= LIMIT and raw.endswith(b"\n"))
        value = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
        check(isinstance(value, list) and len(value) == 4)
        owner, number, operation, data = value
        check(type(number) is int and number > 0 and isinstance(operation, str))
        check(isinstance(owner, str) and re.fullmatch("[0-9a-f]{32}", owner))
        json.dumps(data, allow_nan=False)
        return owner, number, operation, data
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("Invalid local guest exchange") from None


class Unused(Exception):
    """Caller closed stdin before creating a guest."""


class Endpoint:
    """Adapt only the pipe of the original stand coroutine. SQL is unchanged."""

    def __init__(self, source, sink, action, *, timed=False):
        check(action in ACTIONS)
        self.source = source
        self.sink = sink
        self.action = action
        self.owner = None
        self.current = None
        self.number = 0
        self.closed = False
        self.timed = timed

    def readline(self):
        check(not self.closed and self.current is None)
        if self.number == 0 and self.timed:
            self.ready_at = time.perf_counter_ns()
        raw = self.source.readline(LIMIT + 1)
        if not raw:
            # Let the stand execute its cleanup. No acknowledgement is owed.
            self.closed = True
            if self.number == 0:
                raise Unused
            return ""
        owner, number, operation, data = decode(raw)
        check(number == self.number + 1)
        if self.owner is None:
            check(
                operation == "open"
                and isinstance(data, str)
                and re.fullmatch(r"\+7000[0-9]{7}", data)
            )
            self.owner = owner
            result = data
        else:
            check(owner == self.owner and operation in (self.action, "retire") and data is None)
            result = operation
        self.number = number
        self.current = operation
        return result + "\n"

    def send(self, data):
        if self.closed and self.current is None and data == {"retired": True}:
            return
        operation = self.current
        check(operation is not None and isinstance(data, dict))
        if operation == "open":
            check(data.keys() == {"absent"} and data["absent"] is True)
            if self.timed:
                data = dict(data, ready_at=self.ready_at)
        elif operation == "retire":
            check(data.keys() == {"retired"} and data["retired"] is True)
            self.closed = True
        else:
            check("retired" not in data)
        self.sink.write(encode([self.owner, self.number, operation, data]))
        self.sink.flush()
        self.current = None


def serve():
    from tests_e2e.testence.stand import loyalty_db
    from tests_e2e.testence.stand.service_environment import require_local_services

    require_local_services()
    check(Path.cwd() == Path(os.environ["ND058_APP_ROOT"]) and not Path(".env").exists())
    mode, *options = sys.argv[1:]
    check(mode in ("spend", "reward") and options in ([], ["--clock"]))
    endpoint = Endpoint(
        sys.stdin.buffer,
        sys.stdout.buffer,
        "spend" if mode == "spend" else "read",
        timed=bool(options),
    )
    loyalty_db.sys = SimpleNamespace(
        stdin=endpoint, argv=["loyalty_db", *(["--reward"] if mode == "reward" else [])]
    )
    loyalty_db.send = endpoint.send
    try:
        asyncio.run(loyalty_db.main())
    except Unused:
        check(endpoint.number == 0)
    check(endpoint.closed and endpoint.current is None)


@contextmanager
def channel(root, argv, action, stats, timeout=20, *, timed=False):
    from owned_decoder import owned

    check(action in ACTIONS)
    owner = uuid4().hex
    begin = time.perf_counter_ns()
    # Terminate the entire job on timeout before joining the blocking reader.
    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        owned(argv, os.environ.copy(), cwd=root) as process,
    ):
        stats["launch_ns"] = time.perf_counter_ns() - begin
        if timed:
            stats["launched_at"] = begin
        state = "new"
        number = 0

        def exchange(operation, data=None):
            nonlocal state, number
            check(
                (state == "new" and operation == "open")
                or (state == "ready" and operation in (action, "retire"))
            )
            state = "poisoned"
            number += 1
            start = time.perf_counter_ns()
            process.stdin.write(encode([owner, number, operation, data]))
            process.stdin.flush()
            raw = pool.submit(process.stdout.readline, LIMIT + 1).result(timeout=timeout)
            key, index, op, result = decode(raw)
            check((key, index, op) == (owner, number, operation) and isinstance(result, dict))
            if operation == "open":
                if timed:
                    ready = result.pop("ready_at", None)
                    check(type(ready) is int and begin <= ready <= time.perf_counter_ns())
                    stats["ready_at"] = ready
                check(result.keys() == {"absent"} and result["absent"] is True)
            elif operation == "retire":
                check(result.keys() == {"retired"} and result["retired"] is True)
            else:
                check("retired" not in result)
            stats.setdefault("exchanges", []).append([operation, time.perf_counter_ns() - start])
            state = "closed" if operation == "retire" else "ready"
            return result

        def open_guest(phone):
            check(isinstance(phone, str) and re.fullmatch(r"\+7000[0-9]{7}", phone))
            exchange("open", phone)
            return lambda: exchange(action)

        try:
            yield open_guest
        finally:
            previous = sys.exc_info()[1]
            try:
                if state == "ready":
                    exchange("retire")
                if state == "poisoned":
                    if previous is None:
                        raise ValueError("Unusable local guest channel")
                    if not isinstance(previous, TimeoutError):
                        process.stdin.close()
                        process.wait(timeout=min(2, timeout))
                else:
                    process.stdin.close()
                    code = process.wait(timeout=min(15, timeout))
                    check(state in ("new", "closed") and code == 0)
            except Exception as error:
                if previous is not None:
                    raise BaseExceptionGroup(
                        "Guest body and shutdown failed", [previous, error]
                    ) from None
                raise
            finally:
                stats["closed"] = state
                state = "closed"


if __name__ == "__main__":
    serve()
