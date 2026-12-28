"""Interleaved cost of fingerprint masking with byte equality after every flush."""

import importlib.util
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from urllib.parse import quote

from testence.fingerprints import FingerprintStore


def previous(path):
    spec = importlib.util.spec_from_file_location("testence._prior_fingerprints", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.FingerprintStore


def payload(n, step):
    return dict(
        tag="button",
        role="button",
        ariaLabel="Сохранить",
        testid=None,
        text=f"Save {step}" if n is None else quote(n, safe=""),
        id=f"button-{step}",
        classes=["btn", "active"],
    )


def exercise(factory, path, values, per_session, each):
    # The pytest fixture supplies the initial writer tuple both as
    # configured values and again as the first live tuple.
    live = values
    store = factory(path, worker="", redact_values=values, live_secrets=lambda: live)
    expected = []
    elapsed = 0
    for i in range(1000):
        if per_session and i % per_session == 0:
            live = (*live, f"rotated-{i} / 合成")
        sample = live[-1] if live and i % 4 == 0 else None
        fp = payload(sample, i)
        name = f"tests/test_synthetic.py::test_order[{i}]"
        intent = "click Save"
        target = "role='button' name='Save'"
        start = perf_counter_ns()
        store.record(name, intent, target, fp)
        elapsed += perf_counter_ns() - start
        if each:
            assert store.holds(name, intent, target)
            result = store.get(name, intent)
            assert result is not None
            expected.append(result)
    start = perf_counter_ns()
    store.flush()
    elapsed += perf_counter_ns() - start
    data = path.read_bytes()
    for value in live:
        assert value.encode() not in data and quote(value, safe="").encode() not in data
    path.unlink()
    return elapsed / 1e6, data, expected


def run(root, prior):
    root.mkdir()
    engines = (previous(prior), FingerprintStore)
    for count, interval in ((0, 0), (2, 0), (2, 40), (16, 0)):
        values = tuple(f"synthetic-{i} + /值" for i in range(count))
        durations = [[], []]
        for pair in range(-1, 6):
            matched = [None, None]
            for side in (pair % 2, 1 - pair % 2):
                path = root / f"{count}-{interval}-{pair}-{side}.json"
                ms, data, checked = exercise(engines[side], path, values, interval, pair < 0)
                matched[side] = (data, checked)
                if pair >= 0:
                    durations[side].append(round(ms, 3))
            assert matched[0] == matched[1]
        a, b = durations
        print("initial", count, "rotate every", interval, "ms", durations)
        print(
            "medians",
            round(median(a), 2),
            round(median(b), 2),
            "gain pct",
            round(100 * (1 - sum(b) / sum(a)), 2),
            "wins",
            sum(x > y for x, y in zip(a, b, strict=True)),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]), Path(sys.argv[2]))
