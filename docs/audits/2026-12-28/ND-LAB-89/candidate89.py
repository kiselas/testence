"""Only change the second hidden window in an ignored archive. No driver patch."""

import sys
from pathlib import Path

import series89 as lab

if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    lab.series83.BASE = lab.REV
    lab.series83.archive(root, lab.REV)
    path = root / "check/src/testence/engine/playwright_cdp.py"
    source = path.read_bytes()
    target = b"        tail: tuple[int, ...] = ()"
    assert source.count(target) == 1
    code = b"""        if state == "hidden" and not has_fixed_visibility_backoff(locator):
            early = (100, 99, 101, 250)
"""
    if b"\r\n" in source:
        code = code.replace(b"\n", b"\r\n")
    path.write_bytes(source.replace(target, code + target))
