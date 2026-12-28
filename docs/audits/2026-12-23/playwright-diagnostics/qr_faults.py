"""Bounded adversarial decoder. It exits on its own even if the outer deadline is broken."""

import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import qr_session

DECODER = """
from pathlib import Path
from time import sleep
import os

def matches(label, image):
    root = Path(__file__).parent
    with (root / "actions").open("a", encoding="ascii") as f:
        f.write("call\\n")
    if image == b"ok":
        return True
    if image == b"tail":
        import atexit, sys
        atexit.register(lambda: (sys.stdout.buffer.write(b"extra"), sys.stdout.buffer.flush()))
        return False
    if image == b"crash":
        os._exit(5)
    (root / "waiting").touch()
    sleep(2)
    (root / "late").touch()
    return False
"""


def experiment(root, mode):
    path = root / "synthetic_reader.py"
    path.write_text(DECODER, encoding="utf-8")
    timeout_called = []
    executor = qr_session.ThreadPoolExecutor

    class Short(executor):
        def submit(self, fn, *args, **kwargs):
            after_first = (root / "actions").exists()
            task = super().submit(fn, *args, **kwargs)
            real = task.result

            def wait(timeout):
                if mode == "hang":
                    limit = time.monotonic() + 4
                    while not (root / "waiting").exists():
                        assert time.monotonic() < limit
                        time.sleep(0.005)
                    timeout_called.append(time.monotonic())
                    return real(timeout=0.1)
                return real(timeout)

            if after_first:
                task.result = wait
            return task

    threads = set(threading.enumerate())
    with patch.object(qr_session, "ThreadPoolExecutor", Short):
        try:
            with qr_session.session(path) as read:
                assert read("synthetic", b"ok")
                read("synthetic", mode.encode("ascii"))
        except (ValueError, TimeoutError, BrokenPipeError) as exc:
            kind = type(exc).__name__
        else:
            raise AssertionError("an invalid exchange was accepted")
        elapsed = time.monotonic() - timeout_called[0] if timeout_called else None
        try:
            read("synthetic", b"ok")
        except ValueError:
            pass
        else:
            raise AssertionError("closed worker accepted input")
    assert set(threading.enumerate()) <= threads
    assert (root / "actions").read_text().splitlines() == ["call", "call"]
    print(mode, "error", kind, "delay", elapsed, "late", (root / "late").exists())
    if mode == "hang":
        assert elapsed is not None and 0.09 <= elapsed < 1 and not (root / "late").exists()
        assert kind == "TimeoutError"
        # Leave the directory alive past the worker's own two-second delay.
        time.sleep(2.2)
        assert not (root / "late").exists()
    else:
        assert kind in {"ValueError", "BrokenPipeError"}


def fail_before_release(root):
    from testence._process import _WindowsJob

    path = root / "synthetic_reader.py"
    path.write_text(DECODER, encoding="utf-8")
    with patch.object(_WindowsJob, "assign", side_effect=OSError("controlled job failure")):
        try:
            with qr_session.session(path):
                raise AssertionError("launched without ownership")
        except OSError as error:
            assert str(error) == "controlled job failure"
    assert not (root / "actions").exists()
    print("job assignment refused before reader start")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if os.name == "nt":
        with tempfile.TemporaryDirectory() as name:
            fail_before_release(Path(name))
    for mode in ("crash", "hang", "tail"):
        with tempfile.TemporaryDirectory() as name:
            experiment(Path(name), mode)
