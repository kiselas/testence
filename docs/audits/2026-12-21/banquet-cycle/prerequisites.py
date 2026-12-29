"""Measure only the in-memory mapping guard, independently of any HTTP probes."""

from time import perf_counter

import registry as r

REPEATS = 500


def verify(planned: r.Plans, config: dict) -> bool:
    try:
        r.check_readiness_bindings(planned, config)
    except ValueError:
        return False
    return True


def benchmark(label: str, planned: r.Plans, config: dict, ok: bool) -> None:
    start = perf_counter()
    for _ in range(REPEATS):
        if verify(planned, config) != ok:
            raise ValueError(label)
    ms = (perf_counter() - start) * 1000 / REPEATS
    print("sample", label, len(planned), round(ms, 4), "ms")  # noqa: T201


if __name__ == "__main__":
    planned = r.inventory(r.catalog(r.REGISTRY))
    config = r.readiness_config(r.HERE)
    benchmark("full", planned, config, True)
    for i in range(460, 464):
        key = f"banquets.ru.core-{i}"
        missing = {k: v for k, v in config["scenarios"].items() if k != key}
        benchmark(key, planned, {**config, "scenarios": missing}, False)
