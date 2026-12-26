"""Warm only the local interpreter. Preserve fixture ownership, fresh queries and seed process."""

import json
from contextlib import ExitStack, contextmanager
from time import perf_counter_ns
from unittest.mock import patch


def check(ok):
    if not ok:
        raise ValueError("Invalid prestarted reader lifecycle")


@contextmanager
def overlap(stand, rows):
    team = stand.team_session
    transport = stand.banquet_reader.session
    seed = stand.database
    active = {}

    @contextmanager
    def scope(key):
        check(not active)
        with team(key) as data, ExitStack() as guard:
            active[key] = (guard, {})
            try:
                yield data
            finally:
                active.pop(key)

    def database(key, action):
        if action != "seed":
            return seed(key, action)
        check(key in active)
        guard, state = active[key]
        check(not state)
        start = perf_counter_ns()
        root, argv = stand.command("data", key.hex, "read-session")
        state["phase"] = "opening"
        read = guard.enter_context(transport(key, root, argv))
        ready = perf_counter_ns()
        state["phase"] = "seeding"
        result = seed(key, action)
        done = perf_counter_ns()
        state.update(phase="ready", read=read, root=root, argv=tuple(argv), ready=ready)
        rows.append([ready - start, done - ready])
        return result

    @contextmanager
    def borrow(key, root, argv):
        check(key in active)
        guard, state = active[key]
        check(state.get("phase") == "ready")
        check(root == state["root"] and tuple(argv) == state["argv"])
        state["phase"] = "borrowed"
        with guard.pop_all():
            rows[-1].append(perf_counter_ns() - state["ready"])
            yield state["read"]

    with (
        patch.object(stand, "team_session", scope),
        patch.object(stand, "database", database),
        patch.object(stand.banquet_reader, "session", borrow),
    ):
        yield
    check(not active)


def install(config, folder, stand):
    rows = []
    stack = ExitStack()

    def close():
        stack.close()
        with (folder / "early-reader.json").open("x", encoding="utf-8") as file:
            json.dump(rows, file)

    config.add_cleanup(close)
    stack.enter_context(overlap(stand, rows))
