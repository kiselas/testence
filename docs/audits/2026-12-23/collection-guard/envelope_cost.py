"""Compare complete ledgers and report projection costs with the prior reader."""

import gc
import subprocess
import sys
import tracemalloc
from pathlib import Path
from types import ModuleType

from attempt_projection import measure, validate

from testence.evidence import reader
from testence.export import LoadedRun

BASE = "02ed8ff"


def previous(path):
    raw = subprocess.check_output(["git", "show", f"{BASE}:src/testence/{path}.py"])
    module = ModuleType("testence." + path.replace("/", ".") + "_old")
    module.__package__ = module.__name__.rpartition(".")[0]
    sys.modules[module.__name__] = module
    exec(compile(raw, path, "exec"), module.__dict__)
    return module


def load(root, impl):
    return LoadedRun.from_events(impl.read_run_ledgers(root), root)


def check(root, before):
    # Both sides use the same reporting code. Isolate the reader and adapter only.
    old = before.read_run_ledgers(root)
    new = reader.read_run_ledgers(root)
    assert len(new) == 27047 and old == new
    prior = LoadedRun.from_events(old, root)
    current = LoadedRun.from_events(new, root)
    for result in (prior, current):
        validate(result)
    assert prior.events == current.events and prior.tests == current.tests
    print(root.name, "equal", len(current.tests), len(new), flush=True)


def memory(root, impl):
    gc.collect()
    tracemalloc.start()
    try:
        events = impl.read_run_ledgers(root)
        live, peak = tracemalloc.get_traced_memory()
        assert len(events) == 27047
        return [round(n / (1024**2), 3) for n in (live, peak)]
    finally:
        tracemalloc.stop()


def main(series):
    before = previous("evidence/reader")
    before.adapt_event = previous("identity").adapt_event
    for channel in ("0-full", "0-shell"):
        (root,) = (series / channel / "runs").iterdir()
        check(root, before)
        calls = [lambda func=impl, path=root: load(path, func) for impl in (before, reader)]
        measure(channel, calls, 10)
        print("live/peak MiB", memory(root, before), memory(root, reader), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
