"""Only perturb copies of recorded events. Both readers see the same fault."""

import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from proof import inspect, read_raw_run


def corrupt(events, kind):
    first = next(e for e in events if e["kind"] == "test.start")
    rows = [e for e in events if e.get("proof_id") == first["proof_id"]]
    clicks = [
        e
        for e in rows
        if e["kind"] == "step.start" and (e.get("operation") or {}).get("method") == "click"
    ]
    selection, visible, stored = [e for e in rows if e["kind"] == "assertion"]
    _, receipt, _, cleanup = [e for e in rows if e["kind"] == "api.request"]
    if kind == "missing":
        events.remove(selection)
    elif kind == "duplicate":
        visible.update(assertion_id="a.selection", claim_id="selection")
    elif kind == "save-api":
        clicks[-1]["operation"]["method"] = "post"
    elif kind == "force":
        clicks[1]["weakenings"] = ["force"]
    elif kind == "repair":
        events.insert(events.index(receipt), dict(receipt, method="POST"))
    elif kind == "order":
        receipt["response"]["body"]["order"] = "order-other"
    elif kind == "ui":
        stored["oracle_kind"] = "ui"
    elif kind == "early":
        receipt["seq"] = clicks[-1]["seq"] - 1
    elif kind == "cleanup":
        cleanup["response"]["body"] = receipt["response"]["body"]
    elif kind == "optional":
        next(e for e in events if e["kind"] == "collection.end")["cases"][0]["assertions"][1][
            "required"
        ] = False
    else:
        raise ValueError(kind)


def verify(path, channel):
    inspect(path, 12, channel)
    events = read_raw_run(path / "runs" / ("session-" + path.name))
    for fault in (
        "missing",
        "duplicate",
        "save-api",
        "force",
        "repair",
        "order",
        "ui",
        "early",
        "cleanup",
        "optional",
    ):
        copy = deepcopy(events)
        corrupt(copy, fault)
        with (
            patch("proof.read_raw_run", return_value=copy),
            patch("measure.read_raw_run", return_value=copy),
        ):
            try:
                inspect(path, 12, channel)
            except AssertionError:
                print(channel, "rejected", fault)
            else:
                raise AssertionError(f"accepted {fault}")
    inspect(path, 12, channel)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for mode in ("full", "shell"):
        verify(Path(sys.argv[1]) / f"p0-12-{mode}", mode)
