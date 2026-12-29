"""Change one whitespace byte only on the synthetic HTTP form, after the static check."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from bench import session_scale as scale  # noqa: E402


def main(folder):
    expected = scale.FORM
    changed = expected.replace("\n ", "\n\t", 1)
    assert sum(a != b for a, b in zip(expected.encode(), changed.encode(), strict=True)) == 1
    send = scale.TargetApp.send

    def change(handler, status, data="", kind="application/json", cookie=None):
        if handler.path == "/form" and status == 200:
            assert data == expected
            data = changed
        return send(handler, status, data, kind, cookie)

    args = [
        "session_scale",
        "--out",
        str(folder),
        "--cases",
        "8",
        "--channel",
        "chromium-headless-shell",
    ]
    if sys.argv[2] == "on":
        args.append("--check-integrity")
    with patch.object(scale.TargetApp, "send", change), patch.object(sys, "argv", args):
        try:
            scale.main()
        finally:
            print("actual requests", json.dumps(scale.TargetApp.counts))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    assert sys.argv[2] in ("on", "off")
    main(Path(sys.argv[1]).resolve())
