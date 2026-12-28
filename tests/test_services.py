import subprocess
import sys
import threading
from contextlib import contextmanager, nullcontext
from unittest.mock import patch

import pytest

from testence.services import paired_services

if sys.version_info < (3, 11):
    from exceptiongroup import BaseExceptionGroup


def test_pair_overlaps_both_phases_and_preserves_return_order_and_threads():
    main = threading.get_ident()
    started = threading.Barrier(2, timeout=10)
    stopping = threading.Barrier(2, timeout=10)
    active = {}
    closed = {}

    @contextmanager
    def resource(label):
        owner = threading.get_ident()
        active[label] = owner
        started.wait()
        try:
            yield label
        finally:
            stopping.wait()
            assert owner == threading.get_ident()
            closed[label] = active.pop(label)

    with paired_services(resource("left"), resource(2)) as result:
        assert result == ("left", 2)
        assert main == threading.get_ident()
        assert len({main, *active.values()}) == 3
    assert not active and set(closed) == {"left", 2}


def test_reject_same_instance_before_start():
    manager = nullcontext("one")
    with pytest.raises(ValueError, match="distinct"):
        with paired_services(manager, manager):
            pytest.fail("shared manager entered")


@pytest.mark.parametrize("broken", [0, 1])
@pytest.mark.parametrize("when", ["startup", "teardown", "crash"])
def test_real_child_is_reaped_on_either_side(broken, when):
    # A local subprocess with an EOF shutdown protocol like the NextDish APIs.
    live = {}
    ready = threading.Barrier(2, timeout=15)
    failure = RuntimeError(when)

    @contextmanager
    def service(index):
        code = (
            "import sys; sys.stdin.buffer.read(1); sys.exit(7)"
            if index == broken and when == "crash"
            else "import sys; sys.stdin.buffer.read()"
        )
        with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE) as child:
            live[index] = child
            try:
                ready.wait()
                if index == broken and when == "startup":
                    raise failure
                yield child.pid
            finally:
                child.stdin.close()
                try:
                    status = child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    raise
                if status or (index == broken and when == "teardown"):
                    raise failure

    entered = False
    with pytest.raises(RuntimeError) as caught:
        with paired_services(service(0), service(1)) as pids:
            entered = True
            assert pids[0] != pids[1] and all(c.poll() is None for c in live.values())
            if when == "crash":
                live[broken].stdin.write(b"x")
                live[broken].stdin.flush()
                assert live[broken].wait(timeout=10) == 7
                assert live[1 - broken].poll() is None
    assert caught.value is failure
    assert entered == (when != "startup")
    assert set(live) == {0, 1}
    assert [live[i].poll() for i in (0, 1)] == [
        7 if i == broken and when == "crash" else 0 for i in (0, 1)
    ]


@pytest.mark.parametrize("broken", [0, 1])
def test_late_sibling_still_closes_after_startup_failure(broken):
    failed = threading.Event()
    calls = []

    @contextmanager
    def service(index):
        if index == broken:
            failed.set()
            raise LookupError("startup")
        assert failed.wait(10)
        try:
            yield index
        finally:
            calls.append(index)

    with pytest.raises(LookupError, match="startup"):
        with paired_services(service(0), service(1)):
            pytest.fail("body entered after failure")
    assert calls == [1 - broken]


def test_enter_and_peer_cleanup_failures_both_surface():
    @contextmanager
    def service(index):
        if index == 0:
            raise OSError("setup")
        yield
        raise RuntimeError("close")

    with pytest.raises(BaseExceptionGroup) as caught:
        with paired_services(service(0), service(1)):
            pytest.fail("body entered after failure")
    assert [str(e) for e in caught.value.exceptions] == ["setup", "close"]


def test_two_startup_errors_prevent_the_body():
    @contextmanager
    def broken(label):
        raise ValueError(label)
        yield

    with pytest.raises(BaseExceptionGroup) as caught:
        with paired_services(broken("first"), broken("second")):
            pytest.fail("body entered after failure")
    assert [str(e) for e in caught.value.exceptions] == ["first", "second"]


def test_failed_assertion_and_both_teardowns_survive():
    @contextmanager
    def service(label):
        yield
        raise RuntimeError(label)

    with pytest.raises(BaseExceptionGroup) as caught:
        with paired_services(service("one"), service("two")):
            raise AssertionError("mismatch")
    assert [str(e) for e in caught.value.exceptions] == ["mismatch", "one", "two"]


@pytest.mark.parametrize("error", [AssertionError("failed"), KeyboardInterrupt()])
def test_body_failure_keeps_identity_and_is_not_suppressible(error):
    closed = []

    @contextmanager
    def suppressor():
        try:
            yield
        except BaseException:
            pass
        finally:
            closed.append(True)

    with pytest.raises(type(error)) as caught:
        with paired_services(suppressor(), suppressor()):
            raise error
    assert caught.value is error and closed == [True, True]


def test_second_submission_failure_closes_first_service():
    from concurrent.futures import ThreadPoolExecutor

    closed = threading.Event()

    @contextmanager
    def resource():
        try:
            yield
        finally:
            closed.set()

    original = ThreadPoolExecutor.submit
    calls = []

    def submit(self, *args, **kwargs):
        if calls:
            raise RuntimeError("no second worker")
        calls.append(True)
        return original(self, *args, **kwargs)

    with (
        patch.object(ThreadPoolExecutor, "submit", submit),
        pytest.raises(RuntimeError, match="no second"),
    ):
        with paired_services(resource(), resource()):
            pytest.fail("body entered after submit error")
    assert closed.is_set()
