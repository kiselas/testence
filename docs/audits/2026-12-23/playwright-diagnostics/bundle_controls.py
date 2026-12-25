"""Synthetic substitutions before preview startup, including cross-run and cross-client swaps."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bundle_plugin import PORTS, PROFILE, checked, receipt, routes


def reject(func, *args):
    try:
        func(*args)
    except ValueError:
        return 1
    raise AssertionError("Unexpected acceptance")


def trial(root):
    count = 0
    run = "1" * 32
    dist = root / ("vite-" + "a" * 32)
    files = {"index.html": "ok", "assets/app.js": "entry", "assets/chunk.js": "lazy"}
    for path, text in files.items():
        dest = dist / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    good = receipt(root, dist, run)
    assert checked(root, dist, run, good) == dist
    count += reject(checked, root, dist, "2" * 32, good)
    count += reject(checked, root / "other", dist, run, good)
    count += reject(checked, root, dist, run, dict(good, directory="vite-" + "b" * 32))
    count += reject(
        checked, root, dist, run, dict(good, profile={**PROFILE, "VITE_INSTANCE_PROFILE": "intl"})
    )
    for k in (*PROFILE, "VITE_EXTRA"):
        with patch.dict(os.environ, {k: "foreign"}):
            count += reject(checked, root, dist, run, good)
    for name in ("index.html", "assets/app.js", "assets/chunk.js"):
        file = dist / name
        file.write_text("changed", encoding="utf-8")
        count += reject(checked, root, dist, run, good)
        file.unlink()
        count += reject(checked, root, dist, run, good)
        file.write_text(files[name], encoding="utf-8")
    (dist / "unexpected").write_text("extra", encoding="utf-8")
    count += reject(checked, root, dist, run, good)
    for port, expected in PORTS.items():
        path = root / f"{port}.jsonl"
        path.write_text("", encoding="utf-8")
        count += reject(routes, path, port)
        valid = json.dumps([expected, "other", 200]) + "\n"
        path.write_text(valid, encoding="utf-8")
        assert len(routes(path, port)) == 1
        for other in (0, *PORTS.values()):
            if other != expected:
                path.write_text(
                    valid + json.dumps([other, "command", 200]) + "\n" + valid, encoding="utf-8"
                )
                count += reject(routes, path, port)
    return count


if __name__ == "__main__":
    with TemporaryDirectory() as temp, patch.dict(os.environ, PROFILE):
        count = trial(Path(temp))
        assert count == 28
        print("rejected", count)
