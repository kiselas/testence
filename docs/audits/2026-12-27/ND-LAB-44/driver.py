"""Run one 12-order measurement, optionally with a local worker timing probe."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "bench"))
import session_scale as fixture  # noqa: E402


def measure(path, mode):
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    assert mode in ("plain", "trace", "stamp", "frames")
    if mode in ("stamp", "frames"):
        meter = (HERE / "frames.js").read_text(encoding="utf-8")
        assert meter.count("OBSERVE") == 1
        script = meter.replace("OBSERVE", "true " if mode == "frames" else "false")
        send = fixture.TargetApp.send

        def page(self, status, data="", kind="application/json", cookie=None):
            if kind == "text/html":
                assert self.path == "/form" and status == 200
                data += "<script>" + script + "</script>"
            return send(self, status, data, kind, cookie)

        fixture.TargetApp.send = page
    if mode != "plain":
        os.environ["LAB44_DIR"] = str(path)
        os.environ["LAB44_METER"] = (HERE / "meter.cjs").as_posix()
        fixture.START_PROBE += "\n" + (HERE / "probe.py").read_text(encoding="utf-8")
    sys.argv = [sys.argv[0], "--out", str(path), "--cases", "12", "--offset-ms", "0"]
    fixture.main()


if __name__ == "__main__":
    measure(Path(sys.argv[1]).resolve(), sys.argv[2])
