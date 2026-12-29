"""Diagnostic only. Time opener construction and a per-thread, per-run reuse prototype."""

import json
import runpy
import sys
import tempfile
import threading
import urllib.request
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

from testence import readiness

PROBE = runpy.run_path(str(Path(__file__).with_name("prepare.py")))
BUILD = urllib.request.build_opener
PROXIES = urllib.request.getproxies


def trial(root, mode, workers, reuse):
    state = threading.local()
    proxy_ms = []
    overhead = []
    builds = []
    calls = []

    def proxy():
        start = perf_counter()
        try:
            return PROXIES()
        finally:
            proxy_ms.append(1000 * (perf_counter() - start))

    def timed(handler):
        start = perf_counter()
        try:
            assert isinstance(handler, readiness._LoopbackHandler)
            calls.append(handler.limit)
            # Prototype only for this fixture with a single local HTTP origin.
            # Recheck proxy configuration every time. Never reuse connections,
            # requests, TLS settings or responses. A redirect is a new request.
            if reuse:
                proxies = proxy()
                cached = getattr(state, "cached", None)
                if cached:
                    last, owner, opener = cached
                    if (
                        last == proxies
                        and owner.host == handler.host
                        and owner.context is handler.context
                    ):
                        owner.request = handler.request
                        owner.limit = handler.limit
                        return opener
                builds.append(1)
                opener = BUILD(urllib.request.ProxyHandler(proxies), handler)
                state.cached = (proxies, handler, opener)
                return opener
            builds.append(1)
            return BUILD(handler)
        finally:
            overhead.append(1000 * (perf_counter() - start))

    with (
        patch.object(urllib.request, "build_opener", timed),
        patch.object(urllib.request, "getproxies", proxy),
    ):
        result = PROBE["run"](root, mode, workers, 250)
    assert calls == [0.25] * 26 and result["connect"] == [0.25]
    assert len(proxy_ms) == 26 and len(overhead) == 26
    if not reuse:
        assert len(builds) == 26
    return result["report"], {
        "wall": result["checks"],
        "proxy": round(sum(proxy_ms), 3),
        "setup": round(sum(overhead), 3),
        "builds": len(builds),
    }


def main(output, reverse):
    with tempfile.TemporaryDirectory() as tmp, output.open("x", encoding="utf-8") as file:
        root = Path(tmp)
        (root / "plan.json").write_text(json.dumps(PROBE["PLAN"]), encoding="utf-8")
        orders = list(permutations(("fresh", "reuse")))
        if reverse:
            orders.reverse()
        for workers in (2, 1) if reverse else (1, 2):
            for mode in ("mixed", "ready") if reverse else ("ready", "mixed"):
                samples = []
                reference = None
                for index in range(-1, 12):
                    pair = {}
                    for how in orders[index % 2]:
                        report, pair[how] = trial(root, mode, workers, how == "reuse")
                        if reference is None:
                            reference = report
                        assert report == reference
                    print(json.dumps([workers, mode, index, pair]), file=file, flush=True)
                    if index >= 0:
                        samples.append(pair)
                medians = {
                    how: {key: median(p[how][key] for p in samples) for key in pair[how]}
                    for how in pair
                }
                deltas = [p["reuse"]["wall"] - p["fresh"]["wall"] for p in samples]
                print(
                    json.dumps(
                        {
                            "mode": mode,
                            "workers": workers,
                            "ms": medians,
                            "delta": round(median(deltas), 3),
                            "faster": sum(d < 0 for d in deltas),
                        }
                    )
                )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:] == ["--reverse"])
