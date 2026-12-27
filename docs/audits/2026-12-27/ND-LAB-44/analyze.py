"""Join the driver and client by RPC ID; keep one timeline for each worker."""

import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-43"))
from clicks import one  # noqa: E402
from compare_runs import inspect  # noqa: E402

sys.path.insert(0, str(HERE.parents[1] / "2026-12-26/ND-LAB-25"))
from phases import align, overlap, read  # noqa: E402

from testence.timing import compare  # noqa: E402


def trace(py, driver):
    lo, hi = align(py, driver)
    shift = (lo + hi) / 2
    source = driver["cdp"]
    assert len({c[0] for c in source}) == len(source)
    assert all(c[2] <= c[3] for c in source)
    assert [c[2] for c in source] == sorted(c[2] for c in source)
    net = driver["network"]
    posts = 0
    for cmd, remote in zip(py["calls"], driver["calls"], strict=True):
        if cmd[1] != "click":
            continue
        key, _, s, f, t = cmd
        _, _, a, b = remote
        inside = [r for r in source if r[2] < b and r[3] > a]
        assert all(r[5] is False for r in inside)
        busy = overlap(a, b, [(r[2], r[3]) for r in inside])
        (states,) = [r for r in inside if r[4] == "checkElementStates"]
        mouse = [r for r in inside if r[1] == "Input.dispatchMouseEvent"]
        assert [r[4] for r in mouse] == ["mouseMoved", "mousePressed", "mouseReleased"]
        assert states[1] == "Runtime.callFunctionOn"
        assert all(m[3] <= b for m in mouse)
        first, stop = states[2:4]
        assert a <= first <= stop <= mouse[0][2] <= b
        req, resp = net[2 * posts : 2 * posts + 2]
        assert len(req) == 2 and len(resp) == 4 and mouse[2][2] <= req[0] <= resp[0]
        posts += 1
        yield dict(
            id=key,
            window=[mouse[2][2], b],
            error=(hi - lo) / 2,
            wire=t - s,
            send=f - s,
            pre=a + shift - s,
            post=t - b - shift,
            rpc=b - a,
            driver=b - a - busy,
            cdp=busy,
            ready=stop - first,
            other=busy - (stop - first),
            request=req[0] - a,
            http=resp[3] - resp[2],
            mouse=mouse[-1][3] - mouse[0][2],
            pressed=[edge - first for edge in mouse[1][2:4]],
        )
    assert len(net) == posts * 2


def details(py, node, mode):
    extra = list(trace(py, node))
    if mode in ("frames", "stamp"):
        for entry, mark in zip(extra, node["frames"], strict=True):
            seen, trusted, visible, down, click, ticks = mark
            assert entry["window"][0] <= seen <= entry["window"][1]
            assert trusted is True and visible is True
            assert 0 < down <= click and ticks == sorted(ticks)
            assert (mode == "frames") == bool(ticks)
            # One pending callback may run between pointerdown and click.
            assert all(0 <= t <= click for t in ticks)
            assert not ticks or (ticks[0] <= down and all(t <= down for t in ticks[:-1]))
            entry.update(down=down, click=click)
            if ticks:
                entry.update(frame=ticks[0], tail=down - ticks[0], ticks=ticks)
                pressed = entry["pressed"]
                bounds = [edge + ticks[0] - down for edge in pressed]
                entry.update(frame_bounds=bounds)
    return extra


def record(path, mode):
    rows = list(one(path))
    detailed = mode != "plain"
    output = []
    for worker in sorted({r[1] for r in rows}):
        local = [r for r in rows if r[1] == worker]
        extra = [{} for r in local]
        if detailed:
            py = read(path / f"python-{worker}.json")
            node = read(path / f"node-{worker}.json")
            extra = details(py, node, mode)
        for (role, w, seq, step, engine), detail in zip(local, extra, strict=True):
            if detailed:
                assert engine + 0.1 >= detail["wire"]
            output.append(
                dict(
                    label=path.name,
                    mode=mode,
                    role=role,
                    worker=w,
                    seq=seq,
                    step=step,
                    engine=engine,
                    **detail,
                )
            )
    assert len(output) == 12
    return output


def dist(vals):
    group = sorted(vals)
    return [
        round(f, 3)
        for f in (statistics.median(group), group[math.ceil(0.95 * len(group)) - 1], max(group))
    ]


def analyze(root):
    times = read(root / "times.json")
    assert len(times) == 2 and len({len(v) for v in times.values()}) == 1
    assert all(v and all(t > 0 and math.isfinite(t) for t in v) for v in times.values())
    rows = []
    pairs = []
    ref = None
    for i in range(len(next(iter(times.values())))):
        sides = []
        for mode in times:
            path = root / f"p{i}-{mode}"
            data = read(path / "result.json")
            assert data["run_id"] == "session-" + path.name
            assert data["verified"] == data["variants"] == 12
            assert data["pytest"] == data["ci"] == 0
            stats, report, identity = inspect(path, mode, mixed=False)
            if ref is None:
                ref = identity
            assert identity == ref
            sides.append(report)
            rows.extend(record(path, mode))
        pair = compare(*sides)["workload"]
        assert pair["wall_change_pct"] is not None, pair
        pairs.append(pair)
    (root / "summary.json").write_text(json.dumps(dict(pairs=pairs, rows=rows), indent=2))
    print("pairs", len(pairs), [p["wall_change_pct"] for p in pairs])
    for mode in times:
        print(mode, "wall s", dist(times[mode]), "sum", sum(times[mode]))
        for role in ("first", "rest"):
            group = [r for r in rows if r["mode"] == mode and r["role"] == role]
            print(role, len(group), ">=300", sum(r["engine"] >= 300 for r in group))
            for key in (
                "engine",
                "wire",
                "pre",
                "post",
                "error",
                "driver",
                "cdp",
                "ready",
                "other",
                "mouse",
                "http",
                "down",
                "frame",
                "tail",
            ):
                if key in group[0]:
                    print(key, dist([r[key] for r in group]))
            slow = [r for r in group if r["engine"] >= 300 and "ready" in r]
            if slow:
                print(
                    "slow",
                    dist([r["ready"] for r in slow]),
                    "min share",
                    min(r["ready"] / r["engine"] for r in slow),
                )
                print("peak", max(slow, key=lambda r: r["engine"]))
                if mode == "frames":
                    for k in ("frame", "tail"):
                        print("slow", k, bounds(r[k] for r in slow))
    return ref, rows


def bounds(values):
    data = list(values)
    return [round(f(data), 5) for f in (min, statistics.median, max)]


def combine(roots):
    results = [analyze(root) for root in roots]
    assert all(ref == results[0][0] for ref, _ in results)
    slow = [r for _, rows in results for r in rows if r["engine"] >= 300 and "ready" in r]
    if slow:
        print(
            "all slow",
            len(slow),
            "transport",
            bounds(r["pre"] + r["post"] for r in slow),
            "share",
            bounds(r["ready"] / r["engine"] for r in slow),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if len(sys.argv) < 2:
        raise SystemExit("Pass at least one series")
    combine([Path(p) for p in sys.argv[1:]])
