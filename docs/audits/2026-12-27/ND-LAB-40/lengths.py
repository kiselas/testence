"""Keep the hundred fieldsets and their actions constant as the byte count changes."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-39"))
import mixed  # noqa: E402
from document import GAP, LONG, digest  # noqa: E402


def measure(root, pattern, reverse):
    assert pattern in ("steady", "vary") and reverse in (0, 1)
    assert GAP % 2 == 0
    position = 0

    def document(payload, event):
        nonlocal position
        assert payload == LONG and event["kind"] == "doc"
        side = (position % 2) ^ reverse
        amount = GAP // 2 if pattern == "steady" else side * GAP
        position += 1
        data = payload + (b"<!--" + b" " * (amount - 7) + b"-->" if amount else b"")
        event.update(html_bytes=len(data), html_hash=digest(data))
        return data

    mixed.run(root, pattern, reverse, document=document)
    assert position == 48


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, pattern, reverse = sys.argv[1:]
    measure(Path(root).resolve(), pattern, int(reverse))
