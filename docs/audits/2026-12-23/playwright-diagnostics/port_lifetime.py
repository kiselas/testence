"""S8-352. Run only inside the Windows serial lab lock. No CDP client."""

import ctypes
import os
import subprocess
import tempfile
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from time import monotonic, sleep

from port_ready import endpoint
from port_sharing import check_lock, exclusive

from testence._process import _WindowsJob


class JobPids(ctypes.Structure):
    _fields_ = [
        ("assigned", wintypes.DWORD),
        ("listed", wintypes.DWORD),
        ("pids", ctypes.c_size_t * 128),
    ]


def members(job):
    query = job.api.QueryInformationJobObject
    query.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    query.restype = wintypes.BOOL
    info = JobPids()
    if not query(job.handle, 3, ctypes.byref(info), ctypes.sizeof(info), None):
        raise ctypes.WinError(ctypes.get_last_error())
    assert info.assigned == info.listed
    return set(info.pids[: info.listed])


def stop(job, process):
    import _winapi

    start = monotonic()
    job.terminate()
    if _winapi.WaitForSingleObject(process, 5000) != _winapi.WAIT_OBJECT_0:
        raise TimeoutError("Owned root did not exit")
    while members(job):
        if monotonic() - start > 5:
            raise TimeoutError("Owned job is not empty")
        sleep(0.01)
    return round(1000 * (monotonic() - start), 3)


@contextmanager
def browser(executable, profile):
    """The first instruction runs only after assignment to a private kill-on-close job."""
    import _winapi

    profile.mkdir()
    args = [
        str(executable),
        f"--user-data-dir={profile}",
        "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=0",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--host-resolver-rules=MAP * ~NOTFOUND",
        "about:blank",
    ]
    job = _WindowsJob()
    try:
        resume = job.api.ResumeThread
        resume.argtypes = [wintypes.HANDLE]
        resume.restype = wintypes.DWORD
        process, thread, pid, _ = _winapi.CreateProcess(
            str(executable),
            subprocess.list2cmdline(args),
            None,
            None,
            False,
            _winapi.CREATE_NO_WINDOW | 4,  # CREATE_SUSPENDED
            None,
            str(profile),
            subprocess.STARTUPINFO(),
        )
        assigned = False
        try:
            if not job.api.AssignProcessToJobObject(job.handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
            assigned = True
            assert members(job) == {pid}
            if resume(thread) != 1:
                raise RuntimeError("Could not resume the suspended browser")
            yield job, process, pid
        finally:
            try:
                if assigned:
                    elapsed = stop(job, process)
                    print("stopped", pid, "members=0", "ms", elapsed, flush=True)
                else:
                    # No browser code has run. Only this suspended handle is ours.
                    job.terminate_process(process)
                    _winapi.WaitForSingleObject(process, 5000)
            finally:
                _winapi.CloseHandle(thread)
                _winapi.CloseHandle(process)
    finally:
        job.close()


def poll(process):
    import _winapi

    if _winapi.WaitForSingleObject(process, 0) == _winapi.WAIT_TIMEOUT:
        return None
    return _winapi.GetExitCodeProcess(process)


def lock_published(path, process):
    until = monotonic() + 10
    while monotonic() < until:
        if poll(process) is not None:
            raise RuntimeError("Browser stopped before publication")
        try:
            if path.stat().st_size:
                return exclusive(path)
        except (FileNotFoundError, PermissionError):
            pass
        sleep(0.01)
    raise TimeoutError("No file to lock")


def blocked(path, process):
    import _winapi

    denied = 0
    last = None

    def read():
        nonlocal denied, last
        try:
            path.read_text(encoding="ascii")
        except PermissionError as exc:
            assert exc.errno == 13
            denied += 1
            last = exc
            raise
        raise AssertionError("Unexpected successful read while locked")

    handle = lock_published(path, process)
    try:
        check_lock(path)
        start = monotonic()
        try:
            endpoint(read, lambda: poll(process))
        except TimeoutError as exc:
            elapsed = monotonic() - start
            assert last is not None and exc.__cause__ is last
            assert 15 <= elapsed < 18 and poll(process) is None
            check_lock(path)
            print("timeout", "denied", denied, "errno", last.errno, "ms", round(1000 * elapsed, 3))
        else:
            raise AssertionError("Unavailable endpoint accepted")
    finally:
        _winapi.CloseHandle(handle)
    # Inspect the publication only after the terminal timeout. Never connect.
    port, route = path.read_text(encoding="ascii").splitlines()
    assert 0 < int(port) < 65536 and route.startswith("/devtools/browser/")
    return int(port)


def main():
    if os.name != "nt" or not __debug__:
        raise SystemExit("Windows CPython with assertions required")
    executable = (
        Path(os.environ["LOCALAPPDATA"])
        / "ms-playwright/chromium_headless_shell-1234"
        / "chrome-headless-shell-win64/chrome-headless-shell.exe"
    )
    if not executable.is_file():
        raise FileNotFoundError(executable)

    with tempfile.TemporaryDirectory(prefix="port-lifetime-") as directory:
        root = Path(directory)
        control = root / "control"
        target = root / "target"
        with browser(executable, control) as (other, independent, control_pid):
            file = control / "DevToolsActivePort"
            address = endpoint(lambda: file.read_text(encoding="ascii"), lambda: poll(independent))
            with browser(executable, target) as (owned, process, pid):
                number = blocked(target / "DevToolsActivePort", process)
                assert address != f"http://127.0.0.1:{number}"
                before = members(other)
                active = members(owned)
                assert pid in active and control_pid in before and active.isdisjoint(before)
                assert min(len(active), len(before)) > 1
                print("target", pid, len(active), "control", control_pid, len(before), flush=True)
            after = members(other)
            assert control_pid in after and poll(independent) is None
            assert address == endpoint(
                lambda: file.read_text(encoding="ascii"), lambda: poll(independent)
            )
            print("control alive", control_pid, len(after), "same members", before == after)
    assert not root.exists()
    print("both profiles removed")


if __name__ == "__main__":
    main()
