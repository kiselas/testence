"""Measure one isolated guest per original serial loyalty case, never across items."""

import json
import os
import secrets
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import perf_counter_ns as now
from unittest.mock import patch

import pytest
from loyalty_channel import channel, check

CASES = {"test_loyalty_spend": "spend", "test_loyalty_reward": "reward"}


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
    check(not hasattr(session.config, "workerinput"))
    check([item.name for item in session.items] == os.environ["S8361_ITEMS"].split(","))
    check(Path.cwd() == Path(os.environ["ND058_APP_ROOT"]) / "tests_e2e/testence")
    check(os.environ["S8361_MODE"] in {"raw", "strict", "early"})


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    import loyalty_guard as guard

    mode = os.environ["S8361_MODE"]
    kind = CASES[item.name]
    options = {kind: True}
    action = "spend" if kind == "spend" else "read"
    stats = {"kind": kind, "mode": mode, "reads_ns": []}
    original = guard.guest
    begin = now()
    used = False

    def launch(stack):
        root, cmd = guard.guest_command(spend=kind == "spend", reward=kind == "reward")
        at = cmd.index("-m")
        tail = ["tests_e2e.testence.stand.loyalty_db"] + (["--reward"] if kind == "reward" else [])
        check(cmd[at + 1 :] == tail and Path.cwd() == root / "tests_e2e/testence")
        return stack.enter_context(
            channel(root, cmd[: at + 1] + ["loyalty_channel", kind], action, stats)
        )

    @contextmanager
    def guest(**kwargs):
        nonlocal used
        check(not used and kwargs == options)
        used = True
        before = now()
        stats["before_ns"] = before - begin
        with timed_case(stats) as case:
            if mode == "raw":
                phone, read = case.enter_context(original(**kwargs))
            else:
                if mode == "early":
                    case.enter_context(early.pop_all())
                    start = prepared
                else:
                    start = launch(case)
                phone = f"+7000{secrets.randbelow(10_000_000):07d}"
                read = start(phone)
            stats["open_ns"] = now() - before

            def measured():
                tick = now()
                result = read()
                stats["reads_ns"].append(now() - tick)
                return result

            yield phone, measured

    with ExitStack() as early:
        if mode == "early":
            prepared = launch(early)
        with patch.object(guard, "guest", guest):
            try:
                return (yield)
            finally:
                stats["total_ns"] = now() - begin
                output = Path(os.environ["S8361_OUT"])
                with (output / (kind + ".json")).open("x", encoding="utf-8") as file:
                    json.dump(stats, file)
