"""Path normalization costs only. Run from the isolated NextDish suite on a trusted synthetic run."""

import json
import re
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.evidence import read_serial_ledger


def calls(path):
    events = read_serial_ledger(path)
    if not events or any(e["run_id"] != path.name for e in events):
        raise ValueError("invalid run")
    root = Path.cwd()
    result = []
    files = {}
    for e in events:
        if e["kind"] != "assertion":
            continue
        name, sep, line = e["source"].rpartition(":")
        if not sep or not re.fullmatch(r"[a-z0-9_]+\.py", name) or not line.isdigit():
            raise ValueError("unexpected source")
        if name not in files:
            candidate = root / name
            if not candidate.is_file() or candidate.resolve().parent != root.resolve():
                raise ValueError("source outside the suite")
            files[name] = str(candidate)
        result.append((e["proof_id"], files[name], line))
    return result


def normalized(filename, mode):
    path = Path(filename)
    try:
        if mode == "relative":
            resolved = path.resolve()
            cwd = Path.cwd()
            try:
                path = resolved.relative_to(cwd)
            except ValueError:
                path = resolved.relative_to(cwd.resolve())
        else:
            path = path.resolve().relative_to(Path.cwd().resolve())
    except (OSError, ValueError):
        path = Path(path.name)
    return path.as_posix()


def measure(items, mode):
    start = perf_counter_ns()
    rows = []
    cache = {}
    previous = None
    for attempt, filename, line in items:
        if mode == "reuse":
            if attempt != previous:
                cache.clear()
                previous = attempt
            key = (filename, str(Path.cwd()))
            if key not in cache:
                cache[key] = normalized(filename, mode)
            name = cache[key]
        else:
            name = normalized(filename, mode)
        rows.append(f"{name}:{line}")
    ms = (perf_counter_ns() - start) / 1e6
    return round(ms, 3), rows


def main():
    items = calls(Path(sys.argv[1]))
    if not items:
        raise ValueError("missing observations")
    expected = [f"{Path(path).name}:{line}" for _, path, line in items]
    modes = ["current", "relative", "reuse"]
    times = {mode: [] for mode in modes}
    for mode in modes:
        measure(items[:60], mode)
    for i in range(6):
        order = modes[i % 3 :] + modes[: i % 3]
        rows = [(mode, measure(items, mode)) for mode in (order if i < 3 else reversed(order))]
        for mode, (ms, output) in rows:
            if output != expected:
                raise ValueError("source changed")
            times[mode].append(ms)
    print(
        json.dumps(
            {
                "assertions": len(items),
                "attempts": len({k for k, _, _ in items}),
                "files": len({p for _, p, _ in items}),
                "attempt_files": len({(k, p) for k, p, _ in items}),
                "ms": times,
                "medians_ms": {k: median(t) for k, t in times.items()},
            }
        )
    )


if __name__ == "__main__":
    main()
