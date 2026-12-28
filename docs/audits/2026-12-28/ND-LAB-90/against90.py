"""One identical integrity-checked workload on the released core and current source."""

import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import batch90

lab = batch90.lab
BASE = "0ea0481200e64ef6e26387b329310907e015890d"
NEW = "f53c4a2cfc8cf0bbfb6d7df67548615471ca74f4"


def archive(root, candidate=NEW):
    root.mkdir()
    for arm, rev in zip(lab.ARMS, (BASE, candidate), strict=True):
        for ref, paths in (
            (rev, ["src"]),
            (
                NEW,
                [
                    "bench/session_scale.py",
                    "bench/session_form.py",
                    "bench/persistence_proof.py",
                    "bench/loopback_integrity.py",
                ],
            ),
        ):
            raw = subprocess.check_output(["git", "archive", "--format=zip", ref, *paths])
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                z.extractall(root / arm)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not any(os.environ.get(key) for key in ("ALLURE_TESTPLAN_PATH", "PYTEST_PLUGINS"))
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        archive(root, sys.argv[3] if len(sys.argv) > 3 else NEW)
    elif mode == "child":
        assert sys.argv[6] == "plain"
        batch90.child(root, Path(sys.argv[3]), "plain")
    else:
        lab.__file__ = __file__
        lab.series(root, mode, "save", int(sys.argv[3]), "plain")
