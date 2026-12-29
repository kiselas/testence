"""Measure Python stack work without changing frames, parameters or source lookups."""

import json
import linecache
import sys
import traceback
from bisect import bisect_left
from contextlib import contextmanager
from pathlib import Path
from statistics import median

from intervals import analyze, phases
from pairs import clock, measure, playwright_cdp
from playwright._impl import _connection, _sync_base


@contextmanager
def observe():
    mon = sys.monitoring
    tool = next(i for i in range(5, -1, -1) if mon.get_tool(i) is None)
    funcs = {
        f.__code__: f.__name__
        for f in (
            _sync_base._capture_stack_trace,
            traceback.extract_stack,
            _connection._attach_api_call_information,
            linecache.checkcache,
            playwright_cdp.text_collection,
        )
    }
    active = {}
    spans = []

    def start(code, offset):
        assert code not in active
        active[code] = clock()

    def finish(code, offset, result):
        stop = clock()
        spans.append([funcs[code], active.pop(code), stop])

    mon.use_tool_id(tool, "ND-LAB-33")
    try:
        mon.register_callback(tool, mon.events.PY_START, start)
        mon.register_callback(tool, mon.events.PY_RETURN, finish)
        for code in funcs:
            mon.set_local_events(tool, code, mon.events.PY_START | mon.events.PY_RETURN)
        yield spans
    finally:
        for code in funcs:
            mon.set_local_events(tool, code, 0)
        mon.register_callback(tool, mon.events.PY_START, None)
        mon.register_callback(tool, mon.events.PY_RETURN, None)
        mon.free_tool_id(tool)
    assert not active


def report(path):
    blocks = analyze(path)
    cases = phases.read(path / "reads.json")["cases"]
    spans = sorted(phases.read(path / "spans.json"), key=lambda s: s[1])
    starts = [s[1] for s in spans]
    rows = []
    for block in blocks:
        totals = dict.fromkeys(("capture", "extract", "attach", "lookup", "collection"), 0)
        lookups = 0
        for read in cases[block["case"]]["reads"]:
            a, b = [bisect_left(starts, read[key]) for key in ("start", "end")]
            selected = spans[a:b]
            for field, method in (
                ("capture", "_capture_stack_trace"),
                ("extract", "extract_stack"),
                ("attach", "_attach_api_call_information"),
                ("lookup", "checkcache"),
                ("collection", "text_collection"),
            ):
                part = [(x, y) for f, x, y in selected if f == method]
                assert all(read["start"] <= x <= y <= read["end"] for x, y in part)
                if field == "lookup":
                    assert all(
                        any(name == "extract_stack" and s <= x <= y <= t for name, s, t in selected)
                        for x, y in part
                    )
                    lookups += len(part)
                else:
                    assert len(part) == (1 if field == "collection" else read["dispatches"]), (
                        method,
                        len(part),
                        read,
                    )
                totals[field] += sum(y - x for x, y in part)
        stack = totals["capture"] + totals["extract"] + totals["attach"]
        assert (
            totals["lookup"] <= totals["extract"]
            and stack + totals["collection"] <= block["outside"]
        )
        rows.append(
            dict(
                **totals, stack=stack, lookups=lookups, outside=block["outside"], wall=block["wall"]
            )
        )
    for key in rows[0]:
        seq = [r[key] for r in rows]
        print(key, len(rows), round(median(seq), 3), round(sum(seq), 3))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    label = "stackWire"
    if sys.argv[2:] == ["--capture"]:
        with observe() as spans:
            measure(root, label, "aa", 0, 2, True)
        with (root / label / "spans.json").open("x", encoding="utf-8") as file:
            json.dump(spans, file)
    report(root / label)
