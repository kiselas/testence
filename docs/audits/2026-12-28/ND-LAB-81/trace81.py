"""Join the native click to the page using only real input and console receipts."""

import sys
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-26/ND-LAB-25"))
from phases import align, overlap, read  # noqa: E402


def bind_frame(receipt, mouse, state, offset, node_ticks):
    seen, trusted, visible, down, click, packed = receipt
    a, b = state
    lo, hi = offset
    start, n, *events = packed
    assert trusted and visible and start <= down <= click
    assert type(n) is int and 0 <= n < 1000
    frames, ticks = events[:n], events[n:]
    for series in (frames, ticks):
        assert [start, *series, click] == sorted([start, *series, click])
    # A trusted event follows the matching CDP send. The console receipt
    # follows click. Allow for quantisation of performance.now() on both ends.
    lower = max(mouse[1][2] - down, mouse[2][2] - click) - 0.2
    upper = seen - click + 0.2
    assert lower <= upper
    # Work in the Node clock first. Then trim for cross-worker alignment.
    left, right = max(
        ((max(a, s + upper), min(b, t + lower)) for s, t in pairwise([start, *frames, click])),
        key=lambda bounds: bounds[1] - bounds[0],
    )
    return dict(
        frame_gap=max(0, right - left),
        frame_lo=left + hi,
        frame_hi=right + lo,
        page_ticks=sum(left < t + lower and t + upper < right for t in ticks),
        node_ticks=sum(left < t < right for t in node_ticks),
        page_error=upper - lower,
    )


def measure(py, node, clock):
    # Playwright's one-way wait diagnostics have IDs but no reply.
    local, remote = [], []
    for p, r in zip(py["calls"], node["calls"], strict=True):
        assert p[:2] == r[:2]
        if len(p) == 4:
            assert p[1] == "__waitInfo__" and p[2] <= p[3] and r[3] is None
        else:
            local.append(p)
            remote.append(r)
    lo, hi = align({"calls": local}, {"calls": remote})
    assert clock["ticks"] == sorted(clock["ticks"]) and clock["ticks"] and not clock["probes"]
    cdp = node["cdp"]
    assert len({c[0] for c in cdp}) == len(cdp)
    assert [c[2] for c in cdp] == sorted(c[2] for c in cdp)
    assert all(r[2] <= r[3] for r in cdp)
    rpc = [r for r in py["calls"] if r[1] == "click"]
    nav = [r for r in py["calls"] if r[1] == "goto"]
    driver = {r[0]: r for r in node["calls"]}
    last = 0
    for cmd, receipt, goto in zip(rpc, node["frames"], nav, strict=True):
        k, _, s, sent, t = cmd
        assert last < goto[2] <= goto[4] <= s
        last = t
        _, _, a, b = driver[k]
        inside = [r for r in cdp if r[2] < b and r[3] > a]
        assert all(r[5] is False for r in inside)
        busy = overlap(a, b, [(r[2], r[3]) for r in inside])
        (lookup,) = [r for r in inside if r[4] == "querySelectorAll"]
        (state,) = [r for r in inside if r[4] == "checkElementStates"]
        mouse = [r for r in inside if r[1] == "Input.dispatchMouseEvent"]
        assert [r[4] for r in mouse] == ["mouseMoved", "mousePressed", "mouseReleased"]
        q, r = lookup[2:4]
        x, y = state[2:4]
        assert a <= q <= r <= x <= y <= mouse[0][2] <= mouse[2][2] <= receipt[0] <= b
        assert all(m[3] <= b for m in mouse)
        yield dict(
            rpc_id=k,
            rpc=t - s,
            send=sent - s,
            outside=t - s - (b - a),
            node=b - a,
            driver=b - a - busy,
            cdp=busy,
            pre=q - a,
            lookup=r - q,
            to_state=x - r,
            state=y - x,
            to_mouse=mouse[0][2] - y,
            after=b - mouse[0][2],
            state_lo=x + hi,
            state_hi=y + lo,
            node_error=hi - lo,
            **bind_frame(receipt, mouse, (x, y), (lo, hi), clock["ticks"]),
        )


def records(folder, worker):
    return (
        read(folder / f"python-{worker}.json"),
        read(folder / worker),
        read(folder / f"{worker}.ticks"),
    )
