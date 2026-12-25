"""Opt-in concurrency for independent service lifetimes in synchronous fixtures."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from concurrent.futures import FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager, contextmanager
from threading import Event
from typing import Any, TypeVar

if sys.version_info < (3, 11):
    from exceptiongroup import BaseExceptionGroup

_Left = TypeVar("_Left")
_Right = TypeVar("_Right")
_T = TypeVar("_T")


def _hold(manager: AbstractContextManager[_T], ready: Future[_T], release: Event) -> None:
    try:
        # Keep entry and cleanup on the same thread. A successful entry stays
        # alive until the caller finishes or the other service fails to start.
        with manager as value:
            ready.set_result(value)
            release.wait()
    except BaseException as exc:
        if not ready.done():
            ready.set_exception(exc)
        raise


@contextmanager
def paired_services(
    left: AbstractContextManager[_Left], right: AbstractContextManager[_Right]
) -> Iterator[tuple[_Left, _Right]]:
    """Run two independent service contexts around one synchronous fixture.

    Pass two distinct, inert managers. Each must own its startup and shutdown
    timeouts, including cleanup after partial startup. Both must be safe to run
    on separate threads. Return thread-safe values such as endpoints or PIDs.
    Keep Playwright, pytest requests and changes to process globals outside.

    The body runs on the caller's thread, after both entries succeed. Service
    scopes close normally, even on a body failure. They cannot suppress that
    failure or use it for transaction rollback. All errors propagate after
    both workers stop, grouped when more than one operation failed.
    """
    if left is right:
        raise ValueError("paired_services requires two distinct context managers")

    release = Event()
    first: Future[_Left] = Future()
    second: Future[_Right] = Future()
    workers: list[Future[None]] = []
    errors: list[BaseException] = []
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="testence-service") as pool:
        try:
            workers.append(pool.submit(_hold, left, first, release))
            workers.append(pool.submit(_hold, right, second, release))
            signals: tuple[Future[Any], ...] = (first, second)
            done, _ = wait(signals, return_when=FIRST_EXCEPTION)
            # Do not block on a slow sibling before signalling cleanup. The
            # worker futures below hold the original startup/teardown failures.
            if all(item.exception() is None for item in done):
                yield first.result(), second.result()
        except BaseException as exc:
            errors.append(exc)
        finally:
            release.set()

    for worker in workers:
        error = worker.exception()
        if error is not None:
            errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("paired service failures", errors)
