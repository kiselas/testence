"""Replay the navigation schedule after Save in a separate archive only."""

import os
import sys
import zipfile
from pathlib import Path

from read76 import ARMS, base, report
from sources import REV
from sweep import series

WINDOWS = {"base": ARMS["base"], "dense": (99, 99, 102)}


def extract(root):
    root.mkdir()
    with zipfile.ZipFile(root.parent / "original.zip") as archive:
        assert archive.comment.startswith(REV.encode())
        for arm in WINDOWS:
            archive.extractall(root / arm)
    engine = root / "dense/src/testence/engine/playwright_cdp.py"
    source = engine.read_bytes()
    start = source.index(
        b"                        and len(self._waits) >= 2",
        source.index(b"# Only a scheduling hint."),
    )
    end = source.index(b"                        and is_default_test_id", start)
    assert source[start:end].count(b"goto") == 1
    engine.write_bytes(
        source[:start]
        + b"""                        and (
                            (
                                len(self._waits) >= 2
                                and self._waits[-1]["op"] == "wait_until_rendered(skipped)"
                                and self._waits[-2]["op"] == "goto"
                                and self._waits[-2]["ok"]
                            ) or (
                                len(self._waits) >= 1
                                and self._waits[-1]["op"] == "click"
                                and self._waits[-1]["ok"]
                            )
                        )
"""
        + source[end:]
    )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    root, mode = Path(sys.argv[1]).resolve(), sys.argv[2]
    if mode == "extract":
        extract(root)
    else:
        assert mode in ("stock", "probe")
        repeat = 2 if mode == "stock" else 1
        series(root / mode, mode, tuple(WINDOWS), repeat)
        assert (
            base.read(root / mode / "times.json")["identity"]
            == base.read(root.parent / mode / "times.json")["identity"]
        )
        report(root / mode, WINDOWS, 2 * repeat)
