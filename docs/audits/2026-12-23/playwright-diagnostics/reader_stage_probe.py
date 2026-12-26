"""Exercise identity, cancellation, fresh reads and child clocks in a real pipe."""

import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns

import pytest
from loyalty_channel import channel
from loyalty_faults import PHONE
from reader_stage import Worker


def run(root, fault):
    worker = Worker("synthetic")
    old = ["same"]
    item = ["same"]
    stats = {}
    folder = root / fault
    folder.mkdir()
    counter = folder / "counter"
    counter.write_text("0", encoding="ascii")

    def launch(stack, target, info):
        assert target is item and not info
        program = Path(__file__).with_name("loyalty_faults.py").resolve()
        kind = fault if fault in {"normal", "late_clock", "startup"} else "clock"
        cmd = [sys.executable, "-IBS", str(program), "child", "read", kind]
        read = stack.enter_context(channel(folder, cmd, "read", info, timed=True))
        stats["result"] = info
        if fault == "factory":
            raise LookupError
        return read

    if fault == "factory":
        worker.stage(item, launch)
        with ExitStack() as current:
            resource, _ = worker.take(item, current)
            assert resource is None
            with pytest.raises(LookupError):
                worker.check_setup()
        assert not worker.pending and stats["result"]["closed"] == "new"
        return
    worker.stage(item, launch)
    assert not (folder / "queries").exists()
    with ExitStack() as owner:
        with pytest.raises(RuntimeError):
            worker.stage(item, launch)
        with pytest.raises(RuntimeError):
            worker.take(old, owner)
        assert worker.pending is not None
        if fault in {"cancel", "startup"}:
            if fault == "startup":
                with pytest.raises(ValueError):
                    worker.close()
            else:
                worker.close()
            worker.close()
            assert not worker.pending and stats["result"]["closed"] == "new"
            assert not (folder / "queries").exists()
            with pytest.raises(RuntimeError):
                worker.stage(item, launch)
            return
        start, result = worker.take(item, owner)
        worker.check_setup()
        with pytest.raises(RuntimeError):
            worker.take(item, owner)
        worker.close()
        if fault in {"late_clock", "normal"}:
            # Missing or future timestamp. Let the original error propagate during cleanup.
            start(PHONE)
            raise AssertionError("Invalid clock accepted")
        counter.write_text("1", encoding="ascii")
        read = start(PHONE)
        assert result["launched_at"] <= result["ready_at"] <= perf_counter_ns()
        assert read() == {"value": 1}
        counter.write_text("2", encoding="ascii")
        assert read() == {"value": 2}
    assert (folder / "queries").read_text(encoding="ascii") == "12"
    assert (folder / "retired").exists() and result["closed"] == "closed"
    with pytest.raises(ValueError):
        read()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as work:
        for case in ("cancel", "factory", "startup", "normal", "late_clock", "ok"):
            if case in {"normal", "late_clock"}:
                with pytest.raises(ValueError, match="Invalid local guest exchange"):
                    run(Path(work), case)
            else:
                run(Path(work), case)
            print(case, "passed")
