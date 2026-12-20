"""Opt-in timing of fixture setup hooks and request-registered finalizers."""

from __future__ import annotations

import time
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest

from .timing_fixtures import fixture_name


@dataclass
class _Interval:
    children: int = 0


@dataclass
class _Cleanup:
    """Count a teardown once even when several finalizers fail."""

    calls: int = 0
    failed: bool = False
    skipped: bool = False


@dataclass(eq=False)
class FixtureTimings:
    clock: Callable[[], int] = time.perf_counter_ns
    stack: list[_Interval] = field(default_factory=list)
    rows: dict[tuple[str, str], dict[str, int]] = field(default_factory=dict)
    pending: int = 0
    invalid: bool = False

    @contextmanager
    def measure(self, row: dict[str, int], key: str) -> Iterator[None]:
        interval = _Interval()
        self.stack.append(interval)
        start = self.clock()
        try:
            yield
        finally:
            elapsed = self.clock() - start
            if self.stack.pop() is not interval or elapsed < interval.children:
                self.invalid = True
            if self.stack:
                self.stack[-1].children += elapsed
            row[key] += elapsed - interval.children

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_fixture_setup(self, request: Any) -> Generator[None, Any, Any]:
        key = (request.scope, fixture_name(request.fixturename))
        row = self.rows.get(key)
        if row is None:
            row = dict(
                setups=0,
                teardowns=0,
                callbacks=0,
                setup_ns=0,
                teardown_ns=0,
                setup_failed=0,
                setup_skipped=0,
                teardown_failed=0,
                teardown_skipped=0,
            )
            self.rows[key] = row
        row["setups"] += 1
        cleanup = _Cleanup()
        original = request.addfinalizer
        # A SubRequest belongs to this single real fixture activation. Keep pytest's
        # registration order and exception handling. Never patch the class, FixtureDef
        # or its internal finalizer list.
        previous = vars(request).get("addfinalizer")
        self.pending += 1

        def done() -> None:
            self.pending -= 1
            if cleanup.calls:
                row["teardowns"] += 1
                row["callbacks"] += cleanup.calls
                row["teardown_failed"] += int(cleanup.failed)
                row["teardown_skipped"] += int(cleanup.skipped and not cleanup.failed)
            if vars(request).get("addfinalizer") is register:
                if previous is None:
                    del request.addfinalizer
                else:
                    request.addfinalizer = previous
            else:
                self.invalid = True

        def register(finalizer: Callable[[], object]) -> None:
            def timed() -> object:
                __tracebackhide__ = True
                cleanup.calls += 1
                with self.measure(row, "teardown_ns"):
                    try:
                        return finalizer()
                    except pytest.skip.Exception:
                        cleanup.skipped = True
                        raise
                    except BaseException:
                        cleanup.failed = True
                        raise

            original(timed)

        original(done)
        request.addfinalizer = register
        with self.measure(row, "setup_ns"):
            try:
                return (yield)
            except pytest.skip.Exception:
                row["setup_skipped"] += 1
                raise
            except BaseException:
                row["setup_failed"] += 1
                raise

    def snapshot(self) -> list[dict[str, Any]] | None:
        if self.pending or self.stack or self.invalid:
            return None
        return [
            dict(scope=scope, name=name, **stats)
            for (scope, name), stats in sorted(self.rows.items())
        ]
