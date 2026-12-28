"""Bound the gap between a dialog mutation and the native hidden reply."""

import json
import re
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median

from channel_module import transcript
from hidden_contract import HIDDEN, PREFIX, TEXT, owner, verify
from hidden_polls import breakdown, load_polls
from native_waits import check_heading, native_waits, span
from path_clock import offsets
from step_clock_check import validate
from step_sources import signature

from testence.assurance import strict_step_edge
from testence.evidence import read_serial_ledger
from testence.timing_bindings import step_context

# Expected S8-522 operation tree, including 236 native boundaries.
TREE = "5687c07a4a86ae7666083849b2c27cdce64982c38f3940cc3a5da4951b468302"
GUARD = 1_000_000  # 1 ms allowance on each page-reported duration
# Each group lists consecutive visible checks and the later DB-backed checkpoint.
d = "food drink cake"
pub = [(d + " instruction clock", "published")]
dist = [(d, "distributed")]
table = {
    "452": dist
    + [
        ("noted", "noteddb"),
        ("welcome", "moveddb"),
        ("returned", "backdb"),
        ("three", "partialdb"),
        ("seventeen dessert", "timeddb"),
        ("changed", "lastdb"),
    ],
    "453": pub + [("work", "working")],
    "455": pub,
    "465": [
        (d + " " + " ".join(f"t{i}.saved" for i in range(1, 7)), "roster"),
        ("edit.saved", "edited"),
    ],
    "463": [(d, "stored")],
    "458": dist,
    "459": dist + [("noted", "noteddb")],
    "454": dist,
}


def paths(events):
    if not __debug__:
        raise RuntimeError("Enable validation")
    found = {}
    by_case = defaultdict(list)
    for i, e in enumerate(events):
        if e["kind"] != "step.end" or (e["case_id"], e["step"]) not in TEXT:
            continue
        assert i >= 6
        window = events[i - 6 : i + 1]
        assert [x["kind"] for x in window] == [
            "step.start",
            "step.end",
            "step.start",
            "step.end",
            "step.start",
            "assertion",
            "step.end",
        ]
        a, b, c, h, t, ui, u = window
        assert all(
            type(x["seq"]) is int and x["seq"] == i + j - 5 and owner(x) == owner(u)
            for j, x in enumerate(window)
        )
        assert all(
            strict_step_edge(x) and type(x["depth"]) is int and x["depth"] == a["depth"]
            for x in (a, b, c, h, t, u)
        )
        assert all(
            x["status"] == "ok" and type(x["children"]) is int and not x["children"]
            for x in (b, h, u)
        )
        step = int(u["step"][1:])
        assert a["step"] == b["step"] == f"s{step - 2}"
        assert c["step"] == h["step"] == f"s{step - 1}"
        assert (
            a["target"] == "role='button' name='Сохранить'"
            and c["target"] == HIDDEN[e["case_id"], c["step"]]
        )
        assert t["step"] == ui["step"] == u["step"]
        assert (
            ui["claim_id"] == e["case_id"]
            and ui["outcome"] == "passed"
            and ui["oracle_kind"] == "ui"
        )
        for x, y, m in ((a, b, "click"), (t, u, "expect_text")):
            op = y["operation"]
            assert (
                op["method"] == m
                and op["dispatch"] == "returned"
                and x["operation"] == dict(op, dispatch="not_called")
            )
        assert step_context(a["operation"], b["operation"]) == step_context(
            t["operation"], u["operation"]
        )
        pos = e["case_id"], e["step"]
        assert pos not in found
        found[pos] = u["seq"]
        by_case[e["case_id"]].append(ui)
    assert found.keys() == TEXT and by_case.keys() == {PREFIX + k for k in table}
    count = 0
    for case, groups in table.items():
        key = PREFIX + case
        checks = by_case[key]
        j = 0
        for labels, checkpoint in groups:
            for label in labels.split():
                check = checks[j]
                assert check["assertion_id"] == key + "." + label
                j += 1
            stop = checks[j]["seq"] - 6 if j < len(checks) else len(events)
            (db,) = [
                x
                for x in events[check["seq"] + 1 : stop]
                if x["kind"] == "assertion"
                and x.get("assertion_id") == key + "." + checkpoint
                and owner(x) == owner(check)
            ]
            oracle = events[db["seq"] - 2]
            assert (
                oracle["kind"] == "oracle" and oracle["ok"] is True and owner(oracle) == owner(db)
            )
            assert db["oracle_kind"] == oracle["oracle_kind"] == "custom"
            assert db["claim_id"] == key and db["outcome"] == "passed"
            count += 1
        assert j == len(checks)
    assert count == 17
    return list(found.values())


def bounds(mark, seq, edges, reply):
    """The page samples now somewhere inside the post-confirmation sync call."""
    assert type(mark) is list and len(mark) == 6 and all(type(v) is int for v in mark)
    end, before, after, click_age, closed_age, reason = mark
    assert end == seq and 0 <= before < after < 60_000_000_000 and reason in (1, 2)
    assert 0 <= closed_age <= click_age <= 60_000_000_000
    left = edges[end] + before - GUARD
    right = edges[end] + after + GUARD
    # Reject stale page samples, including invalid submits before this click.
    assert left - click_age <= edges[end - 5] and right - click_age >= edges[end - 6]
    assert edges[end - 4] < reply <= edges[end - 3] < edges[end]
    return {
        "click_to_close": click_age - closed_age,
        "read": after - before,
        "lag_min": reply - (right - closed_age),
        "lag_max": reply - (left - closed_age),
        "detached": int(reason == 2),
    }


def marks(folder, watch, sequences):
    file = folder / "save-clock.json"
    if not watch:
        assert not file.exists()
        return {}
    doc = json.loads(file.read_bytes())
    assert type(doc) is dict and set(doc) == {"run", "clock", "errors", "rows"}
    assert doc["run"] == folder.name and doc["errors"] == [] and type(doc["rows"]) is list
    assert doc["clock"] == sha256((folder / "step-clock.json").read_bytes()).hexdigest()
    return dict(zip(sequences, doc["rows"], strict=True))


def audit(suite, folder, watch, polls=False):
    assert watch or not polls
    events = read_serial_ledger(suite / "runs" / folder.name)
    key = signature(folder.name, events, typed_hidden=True)
    assert sha256(transcript(events).encode()).hexdigest() == TREE
    sequences = paths(events)
    clocks = json.loads((folder / "step-clock.json").read_bytes())
    validate(events, clocks)
    edges = offsets(folder, events, clocks)
    waits = native_waits(folder, clocks)
    markers = marks(folder, watch, sequences)
    _, probes = verify(events, typed=True)
    observed: defaultdict[str, Counter[str]] = defaultdict(Counter)
    hidden = {}
    for e in events:
        if e["kind"] == "step.end" and (e["case_id"], e["step"]) in HIDDEN:
            hidden[e["seq"]] = e["case_id"]
            calls = waits[e["seq"]]
            check_heading(calls)
            observed[e["case_id"]].update(
                measured=1, calls=len(calls), repeated=int(len(calls) > 1), timeouts=len(calls) - 1
            )
    assert observed.keys() == probes.keys()
    for case, counts in observed.items():
        assert all(probes[case][k] == v for k, v in counts.items())
    traces = load_polls(folder, polls, hidden, waits, probes)
    metrics: defaultdict[str, list[int]] = defaultdict(list)
    controls: defaultdict[str, list[int]] = defaultdict(list)
    saved = {end - 3 for end in sequences}
    assert saved <= hidden.keys() and len(saved) == 44
    for seq in sorted(hidden.keys() - saved):
        controls["native"].append(span(waits[seq]))
        controls["calls"].append(len(waits[seq]))
        if polls:
            for field, value in breakdown(waits[seq], traces[seq]).items():
                controls[field].append(value)
    for end in sequences:
        calls = waits[end - 3]
        metrics["path"].append(edges[end] - edges[end - 6])
        metrics["native"].append(span(calls))
        metrics["calls"].append(len(calls))
        if watch:
            start, duration, _ = calls[-1]
            reply = edges[end - 4] + start + duration
            window = bounds(markers[end], end, edges, reply)
            if polls:
                window.update(breakdown(calls, traces[end - 3], window))
            for field, value in window.items():
                metrics[field].append(value)
    return key, metrics, controls


def summary(metrics, n=44):
    out = {}
    for field, v in metrics.items():
        assert len(v) == n
        if field in ("calls", "detached", "polls", "cuts"):
            out[field] = sum(v)
        else:
            out[field] = dict(
                total=sum(v) / 1e6,
                median=median(v) / 1e6,
                p95=sorted(v)[ceil(0.95 * len(v)) - 1] / 1e6,
            )
    return out


def observer_cost(plain, watched):
    """Signed paired changes. The observer read itself follows each timed path."""
    assert len(plain["path"]) == len(watched["path"]) == 44
    result = summary(
        {
            field: [b - a for a, b in zip(plain[field], watched[field], strict=True)]
            for field in ("path", "native", "calls")
        }
    )
    result["p95_path_change"] = summary(watched)["path"]["p95"] - summary(plain)["path"]["p95"]
    return result


def series(suite, root, name):
    if not __debug__ or not re.fullmatch(r"save52[34][0-9a-f]{8}", name):
        raise ValueError("Expected new pairedcss save runs")
    extended = name.startswith("save524")
    arms = {}
    others = {}
    expected = None
    for side in "abcdef" if extended else "abcd":
        label = f"s8295-ch{name}{side}"
        folder = root / label / (label + "-pairedcss")
        key, metrics, controls = audit(
            suite, folder, side in ("bcde" if extended else "bc"), extended and side in "cd"
        )
        if expected is None:
            expected = key
        assert expected == key
        arms[side] = metrics
        others[side] = summary(controls, 6)
    if extended:
        return {
            "runs": {k: summary(v) for k, v in arms.items()},
            "other_hidden": others,
            "page_minus_plain": {
                "b-a": observer_cost(arms["a"], arms["b"]),
                "e-f": observer_cost(arms["f"], arms["e"]),
            },
            "driver_minus_page": {
                "c-b": observer_cost(arms["b"], arms["c"]),
                "d-e": observer_cost(arms["e"], arms["d"]),
            },
        }
    return {
        "runs": {k: summary(v) for k, v in arms.items()},
        "observer_minus_plain": {
            "b-a": observer_cost(arms["a"], arms["b"]),
            "c-d": observer_cost(arms["d"], arms["c"]),
        },
    }


if __name__ == "__main__":
    print(
        json.dumps(
            series(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), indent=2, allow_nan=False
        )
    )
