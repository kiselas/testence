"""Loaded by pytest only inside this catalog simulation."""

import json
import os
import sys
import time
from pathlib import Path

worker = os.environ.get("PYTEST_XDIST_WORKER")
if worker:
    sys.path.insert(0, os.environ["LAB56_DIR"])
    from variant import MODES, instrument, snapshot

    receipts = []
    durations = []
    mode = os.environ["LAB56_MODE"]
    assert mode in MODES
    collect = instrument(mode, receipts)

    def timed(scope, locator, css=None):
        if not css:
            return collect(scope, locator, css)
        start = time.perf_counter_ns()
        value = collect(scope, locator, css)
        durations.append((time.perf_counter_ns() - start) / 1e6)
        return value

    snapshot.fingerprint = timed

    def pytest_unconfigure(config):
        with Path(f"{worker}.reads").open("x", encoding="utf-8") as file:
            json.dump(dict(mode=mode, receipts=receipts, durations=durations), file)
