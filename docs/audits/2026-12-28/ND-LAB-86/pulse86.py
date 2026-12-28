"""Isolated timing prototype. Only shorten the yield during in-flight body capture."""

import os
import subprocess
import sys
import time
from pathlib import Path

import series86


def prepare(root):
    series86.series83.BASE = series86.REV
    series86.series83.archive(root, series86.REV)
    path = root / "check/src/testence/engine/playwright_cdp.py"
    source = path.read_bytes()
    start = source.index(b"    def wait_for_response(")
    end = source.index(b"    def ws_mark(", start)
    body = source[start:end]
    lf = b"\r\n" if b"\r\n" in body else b"\n"
    edits = [
        (b"aborted = None", b"aborted = None\n            fast_polls = 4"),
        (
            b"while generation == self.network_generation:",
            b"while generation == self.network_generation:\n                receiving = False",
        ),
        (
            b"if record.failure:",
            b"if record.duration_ms is not None:\n                        receiving = True\n                    if record.failure:",
        ),
        (
            b"page.wait_for_timeout(min(_POLL_MS, remaining))",
            b"gap = _POLL_MS\n                if receiving and fast_polls:\n                    fast_polls -= 1\n                    gap = 1\n                page.wait_for_timeout(min(gap, remaining))",
        ),
    ]
    for before, after in edits:
        assert body.count(before) == 1
        body = body.replace(before, after.replace(b"\n", lf))
    path.write_bytes(source[:start] + body + source[end:])


def run(root, count):
    prepare(root)
    for i in range(count):
        for arm in ("base", "check")[:: 1 if i % 2 == 0 else -1]:
            path = root / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        series86.__file__,
                        str(path),
                        "child",
                        str(project),
                        "base",
                    ],
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=300,
                )
                elapsed = time.perf_counter() - start
            (path / "external.json").write_text(str(elapsed))
            print(path.name, round(elapsed, 4), flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    count = int(sys.argv[2])
    if len(sys.argv) > 3:
        assert sys.argv[3] == "review"
        import review86

        series86.ARMS = ("base", "check")
        review86.summarize(root, count)
    else:
        run(root, count)
