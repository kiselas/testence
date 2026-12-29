"""Audit one serial local ND-058 run. Record offsets, never owners, arguments or data."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch


def check(ok):
    if not ok:
        raise ValueError("Invalid reader lifecycle")


def install(config, folder, stand, qr):
    import banquet_invitation
    from qr_session import session as qr_session
    from stand import invitation_reader

    check(qr in {"fresh", "session"})
    clock = perf_counter_ns
    db = stand.database
    transport = stand.banquet_reader.session
    decode = banquet_invitation.valid_qr
    check(decode is invitation_reader.valid_qr)
    decoder = folder / "reader-clock.json"
    check(not decoder.exists())
    rows = []
    qr_times = []
    stack = ExitStack()
    qr_read = None
    pending = {}

    def database(key, action):
        if action != "seed":
            return db(key, action)
        check(key not in pending)
        start = clock()
        result = db(key, action)
        finish = clock()
        pending[key] = (start, finish)
        return result

    @contextmanager
    def measured(key, root, argv):
        seed_start, seed_end = pending.pop(key)
        created = clock()
        calls = []
        row = dict(seed=seed_end - seed_start, offset=created - seed_end, calls=calls)
        rows.append(row)
        with transport(key, root, argv) as original:
            opened = clock()
            row["start"] = opened - created

            def read(owner, action):
                check(owner == key)
                start = clock()
                value = original(owner, action)
                calls.append([start - opened, clock() - start])
                return value

            try:
                yield read
            finally:
                closing = clock()
                row["lifetime"] = closing - opened
        row["stop"] = clock() - closing

    def single(label, png):
        nonlocal qr_read
        start = clock()
        if qr == "session" and qr_read is None:
            qr_read = stack.enter_context(qr_session(invitation_reader_path))
        result = (decode if qr == "fresh" else qr_read)(label, png)
        elapsed = clock() - start
        check(type(result) is bool)
        qr_times.append([elapsed, result])
        return result

    def close():
        start = clock()
        stack.close()
        stop = clock() - start
        with decoder.open("x", encoding="utf-8") as file:
            json.dump(
                dict(readers=rows, pending=len(pending), mode=qr, qr=qr_times, stop=stop), file
            )

    invitation_reader_path = Path(invitation_reader.__file__).with_name("invitation_qr.py")
    config.add_cleanup(close)
    stack.enter_context(patch.object(stand, "database", database))
    stack.enter_context(patch.object(stand.banquet_reader, "session", measured))
    stack.enter_context(patch.object(banquet_invitation, "valid_qr", single))
