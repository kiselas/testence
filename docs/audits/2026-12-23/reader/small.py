"""Isolate the reader's fixed cost on tiny, cached ledgers with a shared decoder."""

import importlib.util
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.evidence import EvidenceWriter, reader


def measure(old, root: Path, workers: int) -> None:
    controller = EvidenceWriter(root, run_id=f"run{workers}", worker="")
    controller.emit("run.start")
    for number in range(workers):
        worker = EvidenceWriter(root, run_id=f"run{workers}", worker=f"gw{number}")
        worker.emit("note", text="ok")
        worker.close()
    controller.emit("run.end", run_status="passed", exit_code=0)
    controller.close()
    folder = controller.run_dir
    if old.read_run_ledgers(folder) != reader.read_run_ledgers(folder):
        raise ValueError("different events")

    timings: list[list[float]] = [[], []]
    for pair in range(10):
        for arm in (pair % 2, 1 - pair % 2):
            read = (old, reader)[arm].read_run_ledgers
            start = perf_counter_ns()
            for _ in range(40):
                read(folder)
            elapsed = perf_counter_ns() - start
            if pair:
                timings[arm].append(round(elapsed / 40_000_000, 3))
    print(workers, list(map(median, timings)), timings)


if __name__ == "__main__":
    src = Path(sys.argv[1]) / "src/testence/evidence/reader.py"
    spec = importlib.util.spec_from_file_location("testence.evidence.old_reader", src)
    if not spec or not spec.loader:
        raise ImportError("missing baseline")
    old = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = old
    spec.loader.exec_module(old)
    with tempfile.TemporaryDirectory() as temp:
        for count in (0, 4):
            measure(old, Path(temp), count)
