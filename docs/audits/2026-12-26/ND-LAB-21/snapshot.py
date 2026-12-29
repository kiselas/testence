"""Measure one retained POST after varying amounts of synthetic network history."""

from statistics import median
from timeit import timeit
from tracemalloc import get_traced_memory, start, stop

from testence.engine import NetRecord
from testence.engine.network import capture_incomplete, capture_mark, network_since
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def sample(size):
    engine = PlaywrightCdpEngine()
    engine._net.extend(
        NetRecord("GET", f"http://127.0.0.1/api/{i}", 200, i, 1) for i in range(size)
    )
    mark = engine.net_mark()
    current = NetRecord("POST", "http://127.0.0.1/api/save", 201, size, 1)
    engine._net.append(current)

    def old():
        return engine.network_log()[mark:]

    def tail():
        return network_since(engine, mark)

    def checked():
        before = capture_mark(engine)
        records = network_since(engine, mark)
        assert not capture_incomplete(engine, before)
        return records

    variants = (old, tail, checked)
    samples = [[] for _ in variants]
    peaks = []
    for func in variants:
        [request] = func()
        assert request is current
        start()
        try:
            result = func()
            peaks.append(get_traced_memory()[1])
            assert result == [current]
        finally:
            stop()
    for i in range(-3, 30):
        for j in range(3):
            arm = (i + j) % 3
            # 1000 calls per block. Seconds * 1000 gives microseconds per call.
            elapsed = timeit(variants[arm], number=1000) * 1000
            if i >= 0:
                samples[arm].append(elapsed)
    print(
        size,
        "us",
        [round(median(t), 3) for t in samples],
        "peak bytes",
        peaks,
        "delta us",
        round(median(b - a for a, b in zip(samples[0], samples[2], strict=True)), 3),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for n in (0, 100, 1000, 1999):
        sample(n)
