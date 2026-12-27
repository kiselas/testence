"""Paired clean processes. Only time the listener's teardown around shutdown()."""

import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

BASE, NEW = "06948ae", "d368dcd"
HERE = Path(__file__).resolve().parent


def series(root):
    sys.path.insert(0, str(HERE.parent / "ND-LAB-44"))
    from series import run

    for version in (BASE, NEW):
        target = root / version
        target.mkdir()
        raw = subprocess.check_output(
            ["git", "archive", "--format=zip", version, "src", "bench/session_scale.py"]
        )
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            z.extractall(target)
    assert (root / BASE / "bench/session_scale.py").read_bytes() == (
        root / NEW / "bench/session_scale.py"
    ).read_bytes()
    run(root / "orders", [BASE, NEW], 10, driver=Path(__file__).resolve())


def one(output, version):
    assert version in (BASE, NEW)
    source = output.parents[1] / version
    sys.path.insert(0, str(source / "bench"))
    import session_scale as fixture

    import testence.loopback

    assert Path(testence.loopback.__file__).resolve().parents[2] == source
    received = []
    timing = {}

    finished = []
    send = fixture.TargetApp.send

    def observe(self, status, *args, **kwargs):
        send(self, status, *args, **kwargs)
        if 200 <= status < 300:
            received.append(time.perf_counter())

    fixture.TargetApp.send = observe

    class Timed(fixture.LoopbackHTTPServer):
        def finish_request(self, *args):
            super().finish_request(*args)
            finished.append(time.perf_counter())

        def shutdown(self):
            begin = time.perf_counter()
            super().shutdown()
            end = time.perf_counter()
            assert len(received) == 84 and max(received) <= begin
            timing.update(
                shutdown=(end - begin) * 1000,
                last_to_stop=(begin - max(received)) * 1000,
                requests=len(received),
                connections=len(finished),
            )

    fixture.LoopbackHTTPServer = Timed
    sys.argv = [sys.argv[0], "--out", str(output), "--cases", "12"]
    fixture.main()
    assert timing["requests"] == 84
    (output / "stop.json").write_text(json.dumps(timing))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(root)
    else:
        one(root, sys.argv[2])
