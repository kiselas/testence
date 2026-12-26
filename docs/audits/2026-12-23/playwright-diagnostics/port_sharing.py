"""Windows-only S8-347. No browser, application, network or simulated time."""

import multiprocessing
import os
import tempfile
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from time import monotonic

from port_ready import endpoint

PREFIX = "412"
SUFFIX = "35\n/devtools/browser/synthetic"
URL = "http://127.0.0.1:41235"


def exclusive(path):
    import _winapi

    return _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0)


def hold(path, mode, pipe):
    import _winapi

    def receive():
        if not pipe.poll(23):
            raise TimeoutError("No instruction from the reader")
        return pipe.recv_bytes()

    with pipe:
        partial = mode in ("partial", "stop")
        path.write_text(PREFIX if partial else PREFIX + SUFFIX, encoding="ascii")
        handle = exclusive(path)
        try:
            pipe.send_bytes(b"locked")
            command = receive()
        finally:
            _winapi.CloseHandle(handle)
        if command == b"stop":
            return
        assert command == b"release"
        if partial:
            assert receive() == b"publish"
            with path.open("a", encoding="ascii") as output:
                output.write(SUFFIX)
        assert receive() == b"stop"


def check_lock(path):
    import _winapi

    try:
        handle = exclusive(path)
    except PermissionError as exc:
        # Path.read_text reports errno 13 without the native error on CPython.
        assert exc.winerror == 32, exc
    else:
        _winapi.CloseHandle(handle)
        raise AssertionError("Windows did not report ERROR_SHARING_VIOLATION")


def observe(path, mode, owner, pipe):
    denied = partial = complete = 0
    last_denial = None

    def read():
        nonlocal denied, partial, complete, last_denial
        try:
            text = path.read_text(encoding="ascii")
        except PermissionError as exc:
            assert exc.errno == 13
            denied += 1
            last_denial = exc
            if denied == 3 and mode != "timeout":
                pipe.send_bytes(b"stop" if mode == "stop" else b"release")
            raise
        if text == PREFIX:
            partial += 1
            if partial == 3 and mode == "partial":
                pipe.send_bytes(b"publish")
        else:
            assert text == PREFIX + SUFFIX, text
            complete += 1
        return text

    start = monotonic()
    try:
        try:
            result = endpoint(read, lambda: owner.exitcode)
        finally:
            elapsed = monotonic() - start
    except TimeoutError as exc:
        assert mode == "timeout" and not complete and not partial
        assert last_denial is not None and exc.__cause__ is last_denial
        assert owner.is_alive()
        check_lock(path)
        status = "timeout"
    except ValueError as exc:
        assert mode == "stop" and not complete and owner.exitcode == 0
        assert str(exc) == "Local Chromium stopped before attach"
        status = "stopped"
    else:
        assert mode in ("release", "partial") and result == URL
        assert complete == 1 and owner.is_alive()
        if mode == "partial":
            assert partial >= 3
        else:
            assert partial == 0
        status = "ready"
    assert denied >= 3
    if mode == "timeout":
        assert 15 <= elapsed < 19
    else:
        assert elapsed < 15
    return status, denied, partial, complete, round(1000 * elapsed, 3)


def run(mode):
    ctx = multiprocessing.get_context("spawn")
    with tempfile.TemporaryDirectory(prefix="port-sharing-") as directory:
        path = Path(directory) / "DevToolsActivePort"
        parent, child = ctx.Pipe()
        owner = ctx.Process(target=hold, args=(path, mode, child), daemon=True)
        results = SimpleQueue()

        def reader():
            try:
                results.put(observe(path, mode, owner, parent))
            except BaseException as exc:
                results.put(exc)

        with parent, child:
            owner.start()
            child.close()
            try:
                assert parent.poll(5) and parent.recv_bytes() == b"locked"
                check_lock(path)
                task = Thread(target=reader, daemon=True)
                task.start()
                outcome = results.get(timeout=20)
                task.join(timeout=1)
                assert not task.is_alive()
                if isinstance(outcome, BaseException):
                    raise outcome
                if mode != "stop":
                    parent.send_bytes(b"stop")
                owner.join(timeout=3)
                assert owner.exitcode == 0
            finally:
                if owner.is_alive():
                    owner.kill()
                    owner.join(timeout=3)
                owner.close()
        assert owner not in multiprocessing.active_children()
        # A leaked exclusive handle prevents reopening or deleting this file.
        assert path.read_text(encoding="ascii") == (PREFIX if mode == "stop" else PREFIX + SUFFIX)
        path.unlink()
    assert not Path(directory).exists()
    print(mode, *outcome, "clean", flush=True)


if __name__ == "__main__":
    if os.name != "nt" or not __debug__:
        raise SystemExit("Run under Windows CPython with assertions enabled")
    print("case status denied partial complete ms cleanup", flush=True)
    for scenario in ("release", "partial", "stop", "timeout"):
        run(scenario)
