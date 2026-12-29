"""Time the two static integrity fixtures separately from the Save server."""

import io
import json
import os
import subprocess
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-83"))
import series83  # noqa: E402

REV = "34647abfd2251c2eaa3d82d6ec8931c1ae8c7e11"
ARMS = ("base", "check")
ROUNDS = {"probe": 12, "valid": 6, "all": 4, "chromium": 1}


def prepare(root):
    series83.BASE = REV
    series83.archive(root, REV)
    path = root / "check/bench/loopback_integrity.py"
    source = path.read_bytes()
    target = b"target=server.serve_forever, daemon=True"
    assert source.count(target) == 1
    path.write_bytes(
        source.replace(
            target, b'target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True'
        )
    )


def child(out, project, group):
    sys.path.insert(0, str(project / "bench"))
    import loopback_integrity as lab

    assert Path(lab.__file__).resolve() == project / "bench/loopback_integrity.py"
    samples = []
    sizes = []

    class Measured(lab.LoopbackHTTPServer):
        ticks = 0

        def service_actions(self):
            self.ticks += 1
            super().service_actions()

        def shutdown(self):
            self.start = time.perf_counter()
            super().shutdown()

        def server_close(self):
            super().server_close()
            samples.append(dict(stop=time.perf_counter() - self.start, ticks=self.ticks))
            assert self.socket.fileno() < 0

    def timed(browser, size):
        start = time.perf_counter()
        row = probe(browser, size)
        sizes.append(size)
        samples[-1].update(probe=time.perf_counter() - start, size=size, row=row)
        return row

    probe = lab.probe
    with patch.object(lab, "LoopbackHTTPServer", Measured), patch.object(lab, "probe", timed):
        if group in ("valid", "all"):
            series83.child(out, project, group, True)
            clocks = json.loads((out / "durations.json").read_bytes())
            code = 0
        else:
            out.mkdir()
            channel = "chromium" if group == "chromium" else series83.CHANNEL
            capture = io.StringIO()
            start = time.perf_counter()
            with redirect_stdout(capture):
                code = lab.check(channel)
            clocks = dict(preflight=time.perf_counter() - start)
            report = json.loads(capture.getvalue())
            assert code in (0, 2) and report["channel"] == channel
            assert report["samples"] == [s["row"] for s in samples]
            assert code == 0 or group == "chromium"
    assert sizes == [3, 1000] and len(samples) == 2
    for s in samples:
        row = s["row"]
        assert row["served"] == 2 and row["allowed"] == 1
        assert row["blocked"] == row["unexpected"] == 0 and row["checks"]["direct"]
        if not code:
            assert row["checks"] == dict(direct=True, browser=True, dom=True, requests=True)
    clocks.update(stop=sum(s["stop"] for s in samples), ticks=sum(s["ticks"] for s in samples))
    (out / "samples.json").write_text(json.dumps(dict(samples=samples, code=code, clocks=clocks)))


def series(root, group):
    dest = root / group
    dest.mkdir()
    for i in range(ROUNDS[group]):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            path = dest / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(path), "child", str(project), group],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                external = time.perf_counter() - start
            (path / "external.json").write_text(json.dumps(external))
            record = json.loads((path / "samples.json").read_bytes())
            print(
                group, path.name, record["code"], round(external, 4), record["clocks"], flush=True
            )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        prepare(root)
    elif mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4])
    else:
        series(root, mode)
