"""Give a small form the byte length of the large document without adding controls."""

import sys
from pathlib import Path
from unittest.mock import patch

import sender


def measure(path):
    lab = sender.wire.latency.lab
    render = lab.form

    def markup(size, pos, fault):
        page = render(size, pos, fault)
        if size == 100:
            return page
        assert size == 2 and fault == "ok"
        target = len(render(100, pos, fault))
        padded = page + b"<!--" + b"x" * (target - len(page) - 7) + b"-->"
        assert len(padded) == target
        return padded

    print("original bytes", [len(render(n, 0, "ok")) for n in (2, 100)], flush=True)
    with patch.object(lab, "form", markup):
        sender.measure(path)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
