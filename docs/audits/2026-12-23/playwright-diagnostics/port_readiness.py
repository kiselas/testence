"""Private ND-058 Windows readiness experiment. No guest action or external navigation."""

import os
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import monotonic, sleep
from unittest.mock import patch


def endpoint(profile, process, *, clock=monotonic, wait=sleep):
    """Wait for one owned launch. A newline must end the port before it can be used."""
    path = profile / "DevToolsActivePort"
    deadline = clock() + 15
    blocked = None
    while clock() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Local Chromium stopped before attach")
        try:
            text = path.read_text(encoding="ascii")
        except FileNotFoundError:
            pass
        except PermissionError as exc:
            if os.name != "nt":
                raise
            blocked = exc
        else:
            port, sep, _ = text.partition("\n")
            if sep:
                if not (port.isdigit() and 0 < int(port) < 65536):
                    raise ValueError("Invalid local Chromium port")
                if process.poll() is not None:
                    raise RuntimeError("Local Chromium stopped during publication")
                if clock() < deadline:
                    return f"http://127.0.0.1:{int(port)}"
        remaining = deadline - clock()
        if remaining > 0:
            wait(min(remaining, 0.025))
    raise TimeoutError("Local Chromium debug port unavailable") from blocked


class Probe:
    def __init__(self):
        self.elapsed = 0
        self.stopped = False

    def poll(self):
        return 1 if self.stopped else None

    def clock(self):
        return self.elapsed

    def advance(self, seconds):
        self.elapsed += seconds

    def read(self, profile):
        return endpoint(profile, self, clock=self.clock, wait=self.advance)


def controls(tab):
    import _winapi

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        file = root / "DevToolsActivePort"
        payload = "19301\n/devtools/browser/synthetic"
        expected = "http://127.0.0.1:19301"
        probe = Probe()
        file.write_text(payload, encoding="ascii")
        assert probe.read(root) == tab.endpoint(root, probe) == expected
        # A true Windows sharing violation. Use a virtual 15 s deadline.
        handle = _winapi.CreateFile(
            str(file), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0
        )
        try:
            try:
                tab.endpoint(root, probe)
            except PermissionError as exc:
                print("original blocked", type(exc).__name__, exc.errno)
            else:
                raise AssertionError("Missing failure under exclusive lock")
            try:
                probe.read(root)
            except TimeoutError as exc:
                assert isinstance(exc.__cause__, PermissionError) and probe.elapsed == 15
            else:
                raise AssertionError("Persistent lock was accepted")
            probe = Probe()

            def release(seconds):
                nonlocal handle
                probe.advance(seconds)
                if probe.elapsed >= 0.075 and handle is not None:
                    _winapi.CloseHandle(handle)
                    handle = None

            assert endpoint(root, probe, clock=probe.clock, wait=release) == expected
            assert 0.075 <= probe.elapsed <= 0.1
        finally:
            if handle is not None:
                _winapi.CloseHandle(handle)
        # Existence alone does not establish a complete port.
        file.write_text("19", encoding="ascii")
        assert tab.endpoint(root, probe) == "http://127.0.0.1:19"
        probe = Probe()

        def finish(seconds):
            probe.advance(seconds)
            file.write_text(payload, encoding="ascii")

        assert endpoint(root, probe, clock=probe.clock, wait=finish) == expected
        assert probe.elapsed == 0.025
        file.unlink()
        probe = Probe()
        assert endpoint(root, probe, clock=probe.clock, wait=finish) == expected
        assert probe.elapsed == 0.025
        for line in ("0", "65536", "-1", "12x"):
            file.write_text(line + "\n", encoding="ascii")
            try:
                probe.read(root)
            except ValueError:
                continue
            raise AssertionError("Invalid port accepted")
        file.write_text(payload, encoding="ascii")
        probe.stopped = True
        try:
            probe.read(root)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Dead child accepted")
        print(
            "controls ok",
            "lock released",
            "lock timeout",
            "partial",
            "absent",
            "invalid 4",
            "stopped",
        )


def live(tab):
    from playwright.sync_api import sync_playwright

    times = []
    owned = []

    def measured(profile, process):
        owned.append(process)
        start = monotonic()
        result = endpoint(profile, process)
        times.append(round(1000 * (monotonic() - start), 1))
        return result

    # Only the local function used to obtain the port changes in this process.
    with sync_playwright() as pw, patch.object(tab, "endpoint", measured):
        for i in range(12):
            with tab.visible_tab(pw.chromium, "http://127.0.0.1:15166") as page:
                assert page.url == "about:blank" and not page.context.cookies()
                assert tab.switch(page) == tab.SWITCHED
            assert len(owned) == i + 1 and owned[-1].poll() == 0
    print("owned clean exits", len(owned), "ready ms", times, "median", median(times))


if __name__ == "__main__":
    if not __debug__ or os.name != "nt" or sys.argv[2:] not in (["controls"], ["live"]):
        raise RuntimeError("Expected Windows controls or live mode with assertions")
    sys.path.append(str(Path(sys.argv[1]).resolve()))
    from stand import banquet_tab

    if sys.argv[2] == "controls":
        controls(banquet_tab)
    else:
        live(banquet_tab)
