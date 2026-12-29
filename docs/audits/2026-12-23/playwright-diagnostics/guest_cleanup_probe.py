"""S8-362. File-only controls by default. Pass the suite only under the serial lab lock."""

import os
import subprocess
import sys
import tempfile
from functools import partial
from pathlib import Path
from threading import Timer
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch

from guest_cleanup import BUDGET, MAX_ATTEMPTS, Profile
from guest_lifetime import Kind, launch
from port_lifetime import browser, lock_published, members, poll
from port_ready import endpoint
from port_sharing import check_lock, exclusive

from testence._process import _WindowsJob


def controls(root):
    import _winapi

    with Profile(root, prefix="nd448-") as directory:
        assert Path(directory).is_dir()
    assert not Path(directory).exists()

    # With no primary error the cleanup failure must itself escape.
    for slow in (False, True):
        now = [0]

        def advance(_):
            if slow:
                now[0] += 1

        target = Profile(root, prefix="nd448-", clock=lambda: now[0], pause=advance)
        file = target.path / "DevToolsActivePort"
        file.write_text("41235\n", encoding="ascii")
        handle = exclusive(file)
        try:
            with target:
                pass
        except PermissionError as exc:
            assert exc.winerror == 32 and not target.removed
            assert len(target.attempts) == (1 if slow else MAX_ATTEMPTS)
        else:
            raise AssertionError("Cleanup failure disappeared")
        finally:
            _winapi.CloseHandle(handle)
        target.remove_once()

    # A same-name directory created after the original moved does not belong to us.
    target = Profile(root, prefix="nd448-")
    primary = RuntimeError("guest probe")
    try:
        with target:
            target.path.rename(root / "original")
            target.path.mkdir()
            marker = target.path / "neighbor"
            marker.write_bytes(b"untouched")
            raise primary
    except RuntimeError as outer:
        assert outer is primary and "pending" in outer.__notes__[0]
        assert len(target.attempts) == 1 and marker.read_bytes() == b"untouched"
    print("clean, frozen clock, missed deadline, replacement directory: OK", flush=True)


def trial(tab, root, shell, job, release):
    import _winapi

    handle = profile = primary = last = guest = None
    reads = 0

    def pause(seconds):
        nonlocal handle
        sleep(seconds)
        if release and len(profile.failures) == 2:
            _winapi.CloseHandle(handle)
            handle = None

    def folder(*, prefix):
        nonlocal profile
        assert profile is None
        profile = Profile(root, prefix=prefix, pause=pause)
        return profile

    def unavailable(directory, process):
        nonlocal handle, primary, guest
        assert profile.path == directory and guest is None
        guest = process
        file = directory / "DevToolsActivePort"
        handle = lock_published(file, process._handle)
        check_lock(file)

        def read():
            nonlocal last, reads
            try:
                file.read_text(encoding="ascii")
            except PermissionError as exc:
                reads += 1
                last = exc
                raise
            raise AssertionError("Successful read while locked")

        start = monotonic()
        try:
            endpoint(read, process.poll)
        except TimeoutError as exc:
            duration = monotonic() - start
            assert last is not None and exc.__cause__ is last and last.errno == 13
            assert 15 <= duration < 18 and process.poll() is None
            check_lock(file)
            primary = exc
            active = members(job)
            assert process.pid in active and len(active) > 1
            print(
                "guest", process.pid, len(active), "denied", reads, "ms", round(1000 * duration, 3)
            )
            raise
        raise AssertionError("Unexpected endpoint")

    launcher = SimpleNamespace(DEVNULL=subprocess.DEVNULL, Popen=partial(launch, job, shell, root))
    try:
        with (
            patch.object(tab, "subprocess", launcher),
            patch.object(tab, "tempfile", SimpleNamespace(TemporaryDirectory=folder)),
            patch.object(tab, "endpoint", unavailable),
            tab.visible_tab(Kind(), "http://127.0.0.1:15166"),
        ):
            raise AssertionError("Unexpected guest page")
    except TimeoutError as outer:
        assert outer is primary and outer.__cause__ is last
        assert guest.poll() is not None and not members(job)
        assert profile.failures and all(e[2] == 32 for e in profile.failures)
        assert len(profile.attempts) <= MAX_ATTEMPTS and max(profile.attempts) < BUDGET
        assert profile.removed == release and profile.path.exists() != release
        expected = "removed" if release else "pending"
        assert any(expected in note and "winerror=32" in note for note in outer.__notes__)
        if not release:
            check_lock(profile.path / "DevToolsActivePort")
            assert profile.elapsed >= BUDGET or len(profile.attempts) == MAX_ATTEMPTS
        else:
            assert handle is None and len(profile.attempts) == 3 and profile.elapsed < BUDGET
        print(
            expected,
            "attempts ms",
            [round(1000 * t, 3) for t in profile.attempts],
            "cleanup ms",
            round(1000 * profile.elapsed, 3),
            "primary+cause OK, members=0",
            flush=True,
        )
    finally:
        if handle is not None:
            _winapi.CloseHandle(handle)
    if not profile.removed:
        # Lab teardown after ending the experiment. No retry loop after expiration.
        profile.remove_once()
    assert not profile.path.exists()


def live(suite, root):
    sys.path.insert(0, str(suite))
    from stand import banquet_tab as tab

    assert Path(tab.__file__).resolve() == suite / "stand/banquet_tab.py"
    shell = tab.bundled_shell(Kind())
    neighbor = root / "nd448-neighbor"
    neighbor.mkdir()
    marker = neighbor / "DevToolsActivePort"
    marker.write_bytes(b"independent")
    with browser(Path(shell), root / "control") as (other, handle, pid):
        file = root / "control/DevToolsActivePort"
        address = endpoint(lambda: file.read_text(encoding="ascii"), lambda: poll(handle))
        # Snapshot an idle control, after it has started its worker processes.
        until = monotonic() + 3
        while monotonic() < until:
            initial = members(other)
            sleep(0.15)
            if len(initial) > 1 and initial == members(other):
                break
        else:
            raise TimeoutError("Control browser did not settle")

        def snapshot():
            return [
                (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in (neighbor, marker, file)
            ]

        saved = snapshot()
        for release in (False, True):
            before = members(other)
            assert before == initial
            job = _WindowsJob()
            emergency = Timer(32, job.terminate)
            emergency.daemon = True
            emergency.start()
            try:
                trial(tab, root, shell, job, release)
                assert emergency.is_alive()
            finally:
                emergency.cancel()
                emergency.join(2)
                job.close()
            assert pid in before and before == members(other) and poll(handle) is None
            assert address == endpoint(
                lambda: file.read_text(encoding="ascii"), lambda: poll(handle)
            )
            assert saved == snapshot()
            print("control", pid, len(before), "same PIDs, port, neighbor: OK", flush=True)


if __name__ == "__main__":
    if os.name != "nt" or not __debug__ or len(sys.argv) > 2:
        raise SystemExit("Windows CPython with assertions. Optional argument: NextDish suite.")
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="guest-cleanup-") as location:
        if len(sys.argv) == 1:
            controls(Path(location))
        else:
            live(Path(sys.argv[1]).resolve(strict=True), Path(location))
    assert not Path(location).exists()
    print("laboratory directory removed")
