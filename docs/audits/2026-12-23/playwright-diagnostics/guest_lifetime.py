"""S8-359. Observe NextDish guest cleanup on Windows. Use the serial lab lock."""

import ctypes
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from ctypes import wintypes
from functools import partial
from pathlib import Path
from threading import Timer
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch

from port_lifetime import browser, lock_published, members, poll
from port_ready import endpoint
from port_sharing import check_lock

from testence._process import _WindowsJob


class Kind:
    name = "chromium"
    executable_path = str(
        Path(os.environ["LOCALAPPDATA"]) / "ms-playwright/chromium-1234/chrome-win64/chrome.exe"
    )

    def connect_over_cdp(self, *args, **kwargs):
        raise AssertionError("Unexpected CDP attach")


def launch(job, shell, root, args, **kwargs):
    """Keep the original Popen and its terminate/wait. Observe descendants from birth."""
    import _winapi

    assert args[0] == shell and args[-1] == "about:blank"
    assert "--remote-debugging-address=127.0.0.1" in args and "--remote-debugging-port=0" in args
    (profile,) = [Path(arg.split("=", 1)[1]) for arg in args if arg.startswith("--user-data-dir=")]
    assert profile.parent == root and not any(profile.iterdir())
    flags = ["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-component-update"]
    create = _winapi.CreateProcess

    def suspended(app, command, security, thread_security, inherit, options, *rest):
        resume = job.api.ResumeThread
        resume.argtypes = [wintypes.HANDLE]
        resume.restype = wintypes.DWORD
        handles = create(
            app, command, security, thread_security, inherit, options | 4, *rest
        )  # CREATE_SUSPENDED
        process, thread, pid, _ = handles
        try:
            if not job.api.AssignProcessToJobObject(job.handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
            assert members(job) == {pid}
            if resume(thread) != 1:
                raise RuntimeError("Could not resume guest")
            return handles
        except BaseException:
            job.terminate_process(process)
            _winapi.WaitForSingleObject(process, 5000)
            _winapi.CloseHandle(thread)
            _winapi.CloseHandle(process)
            raise

    with patch.object(_winapi, "CreateProcess", suspended):
        return subprocess.Popen([*args[:-1], *flags, args[-1]], **kwargs)


@contextmanager
def keep_primary(pending, **kwargs):
    """Candidate: expose cleanup failure without replacing the active test error."""
    profile = tempfile.TemporaryDirectory(**kwargs)
    try:
        yield profile.name
    except BaseException as primary:
        try:
            profile.cleanup()
        except PermissionError as cleanup:
            primary.add_note(f"Guest profile cleanup deferred (winerror={cleanup.winerror})")
            pending.append(profile)
        raise
    else:
        profile.cleanup()


def observe(tab, root, shell, job, mode):
    import _winapi

    saved = tab.endpoint
    lock = primary = process = profile = None
    reads = 0
    pending = []

    def fail(directory, guest):
        nonlocal lock, primary, process, profile, reads
        process, profile = guest, directory
        file = directory / "DevToolsActivePort"
        lock = lock_published(file, guest._handle)
        check_lock(file)
        if mode == "missing":
            _winapi.CloseHandle(lock)
            lock = None
            file.rename(file.with_suffix(".offline"))

        def read():
            nonlocal reads
            reads += 1
            return file.read_text(encoding="ascii")

        start = monotonic()
        try:
            if mode in ("persistent", "deferred"):
                return endpoint(read, guest.poll)
            return saved(directory, guest)
        except (PermissionError, TimeoutError) as exc:
            duration = (monotonic() - start) * 1000
            primary = exc
            if mode == "denied":
                assert isinstance(exc, PermissionError) and exc.errno == 13
                _winapi.CloseHandle(lock)
                lock = None
            else:
                assert isinstance(exc, TimeoutError) and 15000 <= duration < 18000
                if mode in ("persistent", "deferred"):
                    assert isinstance(exc.__cause__, PermissionError)
                    check_lock(file)
                else:
                    assert not file.exists()
            active = members(job)
            assert guest.pid in active and len(active) > 1
            print(mode, guest.pid, len(active), type(exc).__name__, round(duration, 3), reads)
            raise

    launcher = SimpleNamespace(DEVNULL=subprocess.DEVNULL, Popen=partial(launch, job, shell, root))
    factory = partial(keep_primary, pending) if mode == "deferred" else tempfile.TemporaryDirectory
    folders = SimpleNamespace(TemporaryDirectory=partial(factory, dir=root))
    try:
        with (
            patch.object(tab, "subprocess", launcher),
            patch.object(tab, "tempfile", folders),
            patch.object(tab, "endpoint", fail),
            tab.visible_tab(Kind(), "http://127.0.0.1:15166"),
        ):
            raise AssertionError("Unexpected guest page")
    except (PermissionError, TimeoutError) as outer:
        end = monotonic()
        at_return = members(job)
        assert primary is not None and process.poll() is not None
        remains = profile.exists()
        chain = []
        error = outer
        while error is not None and error not in chain:
            chain.append(error)
            error = error.__context__
        assert primary in chain
        while members(job) and monotonic() - end < 3:
            sleep(0.005)
        print(
            "outer",
            type(outer).__name__,
            getattr(outer, "winerror", None),
            "primary",
            outer is primary,
            "profile_left",
            remains,
            "descendants",
            len(at_return),
            "later",
            len(members(job)),
            "ms",
            round((monotonic() - end) * 1000, 3),
            flush=True,
        )
        assert process.pid not in at_return and not members(job)
        if mode == "deferred":
            assert remains and outer is primary and len(pending) == 1
            assert any("cleanup deferred" in note for note in outer.__notes__)
        elif mode == "persistent":
            assert remains and isinstance(outer, PermissionError)
        else:
            assert outer is primary and not remains
    finally:
        if lock is not None:
            _winapi.CloseHandle(lock)
        for folder in pending:
            folder.cleanup()
            assert not Path(folder.name).exists()
            print("deferred cleanup completed", flush=True)


def run(tab, root, shell, mode):
    job = _WindowsJob()
    emergency = Timer(32, job.terminate)
    emergency.daemon = True
    emergency.start()
    try:
        observe(tab, root, shell, job, mode)
        assert emergency.is_alive()
    finally:
        emergency.cancel()
        emergency.join(2)
        job.close()


def main():
    if os.name != "nt" or not __debug__:
        raise SystemExit("Windows CPython with assertions required")
    sys.dont_write_bytecode = True
    suite = Path(sys.argv[1]).resolve(strict=True)
    sys.path.insert(0, str(suite))
    from stand import banquet_tab as tab

    assert Path(tab.__file__).resolve() == suite / "stand/banquet_tab.py"
    shell = tab.bundled_shell(Kind())
    with tempfile.TemporaryDirectory(prefix="guest-lifetime-") as directory:
        root = Path(directory)
        with browser(Path(shell), root / "control") as (independent, handle, pid):
            file = root / "control/DevToolsActivePort"
            address = endpoint(lambda: file.read_text(encoding="ascii"), lambda: poll(handle))
            for mode in ("missing", "denied", "persistent", "deferred"):
                before = members(independent)
                run(tab, root, shell, mode)
                after = members(independent)
                assert pid in after and poll(handle) is None
                assert address == endpoint(
                    lambda: file.read_text(encoding="ascii"), lambda: poll(handle)
                )
                print("control", pid, len(after), "same members", before == after, flush=True)
    assert not root.exists()
    print("all profiles removed")


if __name__ == "__main__":
    main()
