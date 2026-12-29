"""One time base per navigation, including the two gaps between leaf steps."""

import json
import re
from datetime import datetime
from hashlib import sha256

from transition_report import OWNER

KINDS = ("wall", "host")
MEASURES = ("path", "before_click", "before_button", "leaves")


def offsets(folder, events, clocks):
    """Match the exact step clock, including nested frames, before selecting any path."""
    if not __debug__:
        raise RuntimeError("Enable validation")
    raw = (folder / "step-clock.json").read_bytes()
    data = json.loads((folder / "step-offsets.json").read_bytes())
    assert type(data) is dict and set(data) == {"run", "clock", "starts"}
    assert data["run"] == folder.name and data["clock"] == sha256(raw).hexdigest()
    assert json.loads(raw) == clocks and type(data["starts"]) is list
    windows: dict[int, tuple[int, int]] = {}
    for pair, row in zip(data["starts"], clocks, strict=True):
        assert type(pair) is list and len(pair) == 2
        seq, begin = pair
        duration = row[1]
        assert type(seq) is int and seq == row[0] and seq not in windows
        assert type(begin) is int and type(duration) is int
        assert 0 <= begin <= begin + duration < 2**63
        windows[seq] = (begin, begin + duration)
    stack = []
    edges = {}
    previous = 0
    for event in events:
        if event["kind"] not in ("step.start", "step.end"):
            continue
        seq = event["seq"]
        assert type(seq) is int and seq > previous
        previous = seq
        if event["kind"] == "step.start":
            stack.append(event)
            continue
        start = stack.pop()
        assert start["step"] == event["step"] and start["proof_id"] == event["proof_id"]
        edges[start["seq"]], edges[seq] = windows.pop(seq)
    assert not stack and not windows and edges
    # In a serial worker every start/end must occur in ledger order, even
    # when step.end for a child precedes the end of its parent.
    ticks = [edges[key] for key in sorted(edges)]
    assert ticks[0] == 0 and all(a <= b for a, b in zip(ticks, ticks[1:]))
    return edges


def wall_ns(stamp):
    """Archived UTC stamps have millisecond resolution. Keep arithmetic integral."""
    assert type(stamp) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", stamp
    )
    date = datetime.fromisoformat(stamp[:-1])  # Python 3.10 does not parse Z.
    seconds = ((date.toordinal() * 24 + date.hour) * 60 + date.minute) * 60 + date.second
    return seconds * 1_000_000_000 + date.microsecond * 1_000


def corridor(by_seq, seq, case, edges):
    """Click and enabled edges were validated by transition_report.steps."""
    first = case == 460
    prev = seq - (4 if first else 2)
    group = [by_seq[k] for k in range(prev - 1, seq + 3)]
    click = by_seq[seq]
    for k, event in enumerate(group, start=prev - 1):
        assert type(event["seq"]) is int and event["seq"] == k
        assert all(event[key] == click[key] for key in OWNER)
    start, end = group[:2]
    nav = 8 if first else 9 if case == 455 else 7
    assert start["kind"] == "step.start" and end["kind"] == "step.end"
    assert start["step"] == end["step"] == f"s{nav}" and start["target"] is None
    assert end["status"] == "ok" and type(end["children"]) is int and end["children"] == 0
    for boundary in group[: 3 if first else 2]:
        assert type(boundary["depth"]) is int and boundary["depth"] == 0
    if first:
        wrapper, used = group[2:4]
        assert wrapper["kind"] == "step.start" and wrapper["step"] == "s9"
        assert wrapper["target"] is None and used["kind"] == "native.used"
        assert wrapper["intent"] == used["intent"]
    if edges is None:
        stamps = [wall_ns(e["ts"]) for e in group]
        assert all(a <= b for a, b in zip(stamps, stamps[1:]))
        kind = "wall"
        a, b, c, d, e, f = stamps[:2] + stamps[-4:]
    else:
        kind = "host"
        a, b, c, d, e, f = [edges[s["seq"]] for s in group[:2] + group[-4:]]
    assert 0 <= a <= b <= c <= d <= e <= f
    values = (f - a, c - b, e - d, (b - a) + (d - c) + (f - e))
    return {f"{kind}_{k}": n / 1e6 for k, n in zip(MEASURES, values, strict=True)}


def check_path(row):
    """Keep archived estimates distinct from new samples on the step clock."""
    found = {kind for kind in KINDS if any(f"{kind}_{k}" in row for k in MEASURES)}
    if not found:
        return None
    assert len(found) == 1
    kind = found.pop()
    assert all(f"{kind}_{k}" in row for k in MEASURES)
    assert all(type(row[f"{kind}_{k}"]) in (int, float) for k in MEASURES)
    path, before, after, leaves = [row[f"{kind}_{k}"] for k in MEASURES]
    assert abs(path - before - after - leaves) < 1e-6
    if kind == "host":
        assert abs(leaves - row["three"]) < 1e-6
    else:
        assert all(float(row[f"wall_{k}"]).is_integer() for k in MEASURES)
    return kind
