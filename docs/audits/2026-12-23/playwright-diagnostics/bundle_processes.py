"""Direct timing of the unmodified NextDish API context managers."""

import json
import os
import socket
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter_ns

from testence.services import paired_services


def install(session, stand, folder, mode):
    from bundle_plugin import require

    modules = {item.module for item in session.items}
    require(len(modules) == 1)
    module = modules.pop()
    require(module.processes is stand.processes and stand.PORTS == (18066, 18067))
    original = stand.processes
    require(mode in ("serial", "paired"))

    @contextmanager
    def processes():
        for port in (*stand.PORTS, 15166):
            with socket.socket() as test:
                test.bind(("127.0.0.1", port))
        root = Path(os.environ["ND058_APP_ROOT"]).resolve(strict=True)
        baseline = perf_counter_ns()
        entries = [{}, {}]

        def stamp(index, key):
            entries[index][key] = perf_counter_ns() - baseline

        @contextmanager
        def tracked(index):
            stamp(index, "start")
            with stand.backend(stand.PORTS[index]) as pid:
                stamp(index, "ready")
                try:
                    yield pid
                finally:
                    stamp(index, "release")
            stamp(index, "closed")

        @contextmanager
        def ordered():
            with tracked(0) as first, tracked(1) as second:
                yield first, second

        services = ordered() if mode == "serial" else paired_services(tracked(0), tracked(1))
        with services as (first, second):
            require(first != second)
            with stand.frontend(root):
                yield
        for port in (*stand.PORTS, 15166, 15167):
            with socket.socket() as test:
                test.bind(("127.0.0.1", port))
        verify(entries, mode)
        with (folder / "api.json").open("x", encoding="utf-8") as file:
            json.dump(entries, file)

    module.processes = processes
    session.config.add_cleanup(lambda: setattr(module, "processes", original))


def verify(entries, mode):
    from bundle_plugin import require

    a, b = entries
    for row in entries:
        require(all(type(row[k]) is int for k in ("start", "ready", "release", "closed")))
        require(0 <= row["start"] < row["ready"] < row["release"] < row["closed"])
    require(max(a["ready"], b["ready"]) < min(a["release"], b["release"]))
    if mode == "serial":
        require(a["ready"] <= b["start"] and b["closed"] <= a["release"])
    else:
        require(mode == "paired")
        require(max(a["start"], b["start"]) < min(a["ready"], b["ready"]))
        require(max(a["release"], b["release"]) < min(a["closed"], b["closed"]))
    return {
        "start": (max(r["ready"] for r in entries) - min(r["start"] for r in entries)) / 1e6,
        "stop": (max(r["closed"] for r in entries) - min(r["release"] for r in entries)) / 1e6,
        **{f"start{i}": (r["ready"] - r["start"]) / 1e6 for i, r in enumerate(entries)},
        **{f"stop{i}": (r["closed"] - r["release"]) / 1e6 for i, r in enumerate(entries)},
    }
