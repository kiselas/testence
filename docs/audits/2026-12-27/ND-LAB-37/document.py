"""Change only inert bytes at the end of the synthetic two-row document."""

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-36"))
from transport import lab, measure, witness  # noqa: E402

EXTRA = witness.controls.cycle.EXTRA
SHORT = lab.form(2, 0, "ok") + EXTRA
LONG = lab.form(100, 0, "ok") + EXTRA
GAP = len(LONG) - len(SHORT)
BLANK = b"<!--" + b" " * (GAP - 7) + b"-->"
assert GAP > 7 and len(SHORT + BLANK) == len(LONG)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def document(payload, event):
    assert event["kind"] == "doc" and payload == SHORT
    data = payload + (BLANK if event["variant"] else b"")
    event.update(html_bytes=len(data), html_hash=digest(data))
    return data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, reverse = sys.argv[1:]
    assert reverse in ("0", "1")
    print("bytes", len(SHORT), len(LONG), "gap", GAP)
    measure(Path(root).resolve(), "html", 2, int(reverse), document)
