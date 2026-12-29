"""Separate parent lookup, creating a temporary file, writing and publication."""

import json
import os
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

from bench import prepare


def run(root):
    root.mkdir(exist_ok=False)
    payload = json.dumps(
        prepare(48), ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    for method in ("mkstemp", "exclusive"):
        out = []
        for i in range(-2, 48):
            path = root / f"fp.gw{i % 4}.json"
            now = perf_counter_ns
            a = now()
            path.parent.mkdir(parents=True, exist_ok=True)
            b = now()
            assert path.parent.is_dir()
            c = now()
            if method == "mkstemp":
                fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
            else:
                tmp = path.with_name(f".{uuid4().hex}.tmp")
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            d = now()
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
            e = now()
            os.replace(tmp, path)
            f = now()
            if i >= 0:
                out.append([b - a, c - b, d - c, e - d, f - e])
        print(method, [round(median(t) / 1e6, 4) for t in zip(*out, strict=True)])


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
