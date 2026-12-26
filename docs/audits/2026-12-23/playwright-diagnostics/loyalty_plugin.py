"""Measure isolated loyalty readers for the original cases. No browser objects cross threads."""

import json
import os
import secrets
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import perf_counter_ns as now
from unittest.mock import patch

import pytest
from loyalty_channel import channel, check
from reader_stage import Worker

CASES = {"test_loyalty_spend": "spend", "test_loyalty_reward": "reward"}
STATE = pytest.StashKey[Worker]()


@contextmanager
def timed_case(stats):
    # A failed assertion must still have a receipt for successful guest retirement.
    body_error = None
    closing = None

    def finish(_, error, traceback):
        if closing is not None:
            stats["close_ns"] = now() - closing
            stats["done"] = "open_ns" in stats and error is body_error

    with ExitStack() as case:
        case.push(finish)
        try:
            yield case
        except BaseException as exc:
            body_error = exc
            raise
        finally:
            closing = now()


def pytest_collection_finish(session):
    from stand.service_environment import require_local_services

    require_local_services()
    config = session.config
    workers = int(os.environ["S8364_WORKERS"])
    worker = getattr(config, "workerinput", {})
    check((workers == 2) == bool(worker))
    name = worker.get("workerid", "main")
    if worker:
        check(name in ("gw0", "gw1") and worker["workercount"] == 2)
    check([item.name for item in session.items] == os.environ["S8361_ITEMS"].split(","))
    check(Path.cwd() == Path(os.environ["ND058_APP_ROOT"]) / "tests_e2e/testence")
    modes = {"strict", "first", "ahead"} if workers else {"raw", "strict", "early"}
    check(os.environ["S8361_MODE"] in modes)
    state = Worker(name)
    config.stash[STATE] = state
    config.add_cleanup(state.close)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    # Report a failed launch as this item's setup error, never a pytest internal error.
    item.config.stash[STATE].check_setup()


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef, request):
    if fixturedef.argname != "testence_engine" or STATE not in request.config.stash:
        return (yield)
    stats = request.config.stash[STATE].active
    begin = now()
    result = yield
    stats["engine_at"] = now()
    stats["engine_ns"] = stats["engine_at"] - begin
    return result


def launch(stack, item, stats):
    import loyalty_guard as guard

    kind = CASES[item.name]
    root, cmd = guard.guest_command(spend=kind == "spend", reward=kind == "reward")
    at = cmd.index("-m")
    tail = ["tests_e2e.testence.stand.loyalty_db"] + (["--reward"] if kind == "reward" else [])
    check(cmd[at + 1 :] == tail and Path.cwd() == root / "tests_e2e/testence")
    timed = int(os.environ["S8364_WORKERS"]) > 0
    args = cmd[: at + 1] + ["loyalty_channel", kind] + (["--clock"] if timed else [])
    action = "spend" if kind == "spend" else "read"
    return stack.enter_context(channel(root, args, action, stats, timed=timed))


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    import loyalty_guard as guard

    mode = os.environ["S8361_MODE"]
    kind = CASES[item.name]
    state = item.config.stash[STATE]
    initial = state.started == 0
    prestart = mode == "early" or (mode in ("first", "ahead") and initial)
    original = guard.guest
    begin = now()
    used = False

    @contextmanager
    def guest(**kwargs):
        nonlocal used
        check(not used and kwargs == {kind: True})
        used = True
        before = now()
        stats["before_ns"] = before - begin
        with timed_case(stats) as case:
            if mode == "raw":
                phone, read = case.enter_context(original(**kwargs))
            else:
                if prepared is not None:
                    case.enter_context(early.pop_all())
                    start = prepared
                else:
                    start = launch(case, item, stats)
                phone = f"+7000{secrets.randbelow(10_000_000):07d}"
                read = start(phone)
            stats["open_ns"] = now() - before

            def measured():
                tick = now()
                result = read()
                stats["reads_ns"].append(now() - tick)
                if mode == "ahead" and len(stats["reads_ns"]) == 1 and nextitem is not None:
                    check(initial and nextitem.name in CASES and nextitem is not item)
                    # Only imports. No phone, database access or action for the next case.
                    tick = now()
                    state.stage(nextitem, launch)
                    stats["stage_ns"] = now() - tick
                return result

            yield phone, measured

    with ExitStack() as early:
        if prestart:
            state.stage(item, launch)
        if state.pending is not None:
            prepared, stats = state.take(item, early)
        else:
            # If setup of the previous test failed before it ever reached read(),
            # nothing was launched for this case. It still gets its own fresh channel.
            stats = {}
            prepared = None
        stats.update(
            kind=kind,
            mode=mode,
            worker=state.name,
            position=state.started,
            start_at=begin,
            reads_ns=[],
        )
        state.active = stats
        state.started += 1
        with patch.object(guard, "guest", guest):
            try:
                return (yield)
            finally:
                stats["total_ns"] = now() - begin
                state.active = {}
                output = Path(os.environ["S8361_OUT"])
                with (output / (kind + ".json")).open("x", encoding="utf-8") as file:
                    json.dump(stats, file)
