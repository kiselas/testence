"""Compare seven and one visible control per group with identical submitted units."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import first_byte


def measure(path):
    lab = first_byte.sender.wire.latency.lab
    render = lab.form

    def markup(size, pos, fault):
        page = render(size, pos, fault)
        result = re.sub(
            rb"<label>.*?</label>", lambda m: m[0] if b'name="unit' in m[0] else b"", page
        )
        assert page.count(b"<label>") == size * 7
        assert result.count(b"<label>") == result.count(b'name="unit') == size
        # Keep document length identical too.
        return result + b"<!--" + b"x" * (len(page) - len(result) - 7) + b"-->"

    with patch.object(lab, "form", markup):
        first_byte.measure(path)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
