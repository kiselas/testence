"""Cross the two sequences at one boundary at a time in memory."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from analyze import SEQUENCES, cell, click_trace, timeline
from measure import marks, read_raw_run, trace
from proof import evidence


def reject(label, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except AssertionError:
        print("rejected", label)
    else:
        raise AssertionError(f"accepted {label}")


def check(root, channel):
    paths = {key: root / f"p0-{key}-{channel}" for key in SEQUENCES}
    a, b = paths["ascending"], paths["descending"]
    worker = "gw0"
    node = click_trace(b / f"node-{worker}.json")
    py = json.loads((b / f"python-{worker}.json").read_bytes())
    forward = click_trace(a / f"node-{worker}.json")
    rows = [r for r in cell(b, "descending", channel, True)[0] if r["worker"] == worker]
    timeline(py, node, rows)
    late = deepcopy(node)
    late["network"][0:2] = node["network"][2:4]
    # The old one-sided release check alone would allow a later order's POST.
    trace(py, late)
    reject("later order fetch", timeline, py, late, rows)
    bad = deepcopy(py)
    i = next(i for i, c in enumerate(bad["calls"]) if c[1] == "click")
    bad["calls"][i + 1][1] = "evaluateExpression"
    reject("missing fingerprint read", timeline, bad, node, rows)
    triple = rows[:3]
    ids = SEQUENCES["descending"]
    marks(triple, node["frames"][:3], 0, ids=ids)
    reject("wrong sequence", marks, triple, node["frames"][:3], 0, ids=SEQUENCES["ascending"])
    for k, bad in ((1, False), (2, False), (-1, forward["frames"][2][-1])):
        frames = deepcopy(node["frames"][:3])
        frames[2][k] = bad
        reject(f"third mark {k}", marks, triple, frames, 0, ids=ids)
    for old, new in (("mouseReleased", "mousePressed"), ("mousePressed", "mouseMoved")):
        bad = deepcopy(node)
        event = next(e for e in bad["cdp"] if e[4] == old)
        event[4] = new
        reject(old, trace, py, bad)

    def ledger(path):
        return read_raw_run(path / "runs" / ("session-" + path.name))

    events = ledger(b)
    test = next(e for e in events if e["kind"] == "test.start")
    rows = [e for e in events if e.get("proof_id") == test["proof_id"]]
    number = int(test["test"].split("[")[-1][:-1])
    url = json.loads((b / "testence.json").read_bytes())["base_url"] + "/state"
    evidence(rows, number, url, choice="93,54,12")
    for kind in ("ui", "api", "repair", "wrong button"):
        damaged = deepcopy(rows)
        calls = [e for e in damaged if e["kind"] == "api.request"]
        if kind == "wrong button":
            first = next(e for e in damaged if e["kind"] == "step.end" and e["step"] == "s5")
            first["fingerprint"]["text"] = "Add 12"
        elif kind == "ui":
            selection = next(e for e in damaged if e.get("assertion_id") == "a.selection")
            selection["expected"]["text"] = "12,54,93"
        elif kind == "api":
            calls[1]["response"]["body"]["selection"] = "12,54,93"
        else:
            damaged.insert(damaged.index(calls[1]), dict(calls[1], method="POST"))
        reject(kind, evidence, damaged, number, url, choice="93,54,12")
    # Keep the ids and operation counts but swap the two outer targets.
    damaged = deepcopy(events)
    clicks = [
        e
        for e in damaged
        if e.get("proof_id") == test["proof_id"]
        and e["kind"] == "step.start"
        and (e.get("operation") or {}).get("method") == "click"
    ]
    clicks[0]["target"], clicks[2]["target"] = clicks[2]["target"], clicks[0]["target"]
    with (
        patch("measure.read_raw_run", return_value=damaged),
        patch("proof.read_raw_run", return_value=damaged),
    ):
        reject("swapped targets", cell, b, "descending", channel, True)
    cell(b, "descending", channel, True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for build in ("full", "shell"):
        check(Path(sys.argv[1]), build)
