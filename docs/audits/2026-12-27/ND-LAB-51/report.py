"""Validate each order before comparing paired process and click durations."""

import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from run import CHANNELS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-48"))
from measure import compare, orders, read  # noqa: E402
from measure import read_raw_run as read_raw_run

BINARY = {"shell": "chrome-headless-shell.exe", "full": "chrome.exe"}


def click_trace(file):
    node = read(file)
    cdp = node["cdp"]
    if any(row[3] is None for row in cdp):
        # The final Browser.close can lose its own response on pipe teardown.
        # Audit it separately. Require all commands in the action trace to finish.
        key, method, sent, reply, tag, error = cdp[-1]
        assert (key, method, reply, tag, error) == (-9999, "Browser.close", None, "", None)
        assert all(r[3] is not None and r[3] <= sent for r in cdp[:-1])
        _, name, start, end = node["calls"][-1]
        assert name == "close" and start <= sent <= end
        assert all(r[3] <= start for r in node["calls"] if r[1] == "click")
        print("terminal CDP close without reply", file.parent.name, file.name, sent, start, end)
        return dict(node, cdp=cdp[:-1])
    return node


def validate(path, channel, traced):
    result = read(path / "result.json")
    assert result["channel"] == CHANNELS[channel]
    for name, file in (("test", "test_save.py"), ("plan", "plan.json")):
        assert hashlib.sha256((path / file).read_bytes()).hexdigest() == result[name + "_sha256"]
    assert (path / "test_save.py").read_text(encoding="utf-8").count(
        'assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]'
    ) == 1
    workers = result["timing"]["workers"]
    assert len(workers) == 4 and sum(w["attempts"] for w in workers) == 12
    assert all(
        w["attempts"] == w["completed"] == w["measured"] and w["repeated_attempts"] == 0
        for w in workers
    )
    close = result["timing"]["browser_close"]
    assert close["n"] == close["worker_exit_n"] == 4 and not close["failed"]
    assert not close["deadline_exceeded"] and not close["missing_duration"]
    actual = sorted(path.glob("*.browser"))
    nodes = sorted(path.glob("node-*.json"))
    if traced:
        assert len(actual) == len(nodes) == 4
        for worker in range(4):
            stamp = path / f"node-gw{worker}.json.browser"
            assert stamp.read_text() == BINARY[channel]
    else:
        assert not actual and not nodes and not list(path.glob("python-*.json"))
    rows, workload, timing = orders(
        path, "eager" if traced else "plain-eager", read_node=click_trace
    )
    assert sorted(r["order"] for r in rows if r["index"] == 1) == list(range(12))
    assert len([r for r in rows if r["index"] == 1 and r["first"]]) == 4
    startup = [w["attempt_order"]["first"]["phases"]["setup"]["ms"] for w in workers]
    return (
        rows,
        workload,
        timing,
        dict(
            pytest=result["clock"]["pytest_ms"],
            through=result["clock"]["through_ci_ms"],
            setup=statistics.median(startup),
            close=close["p50_ms"],
        ),
    )


def paired(a, b):
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    print(
        "full / shell / paired gain / wins / totals",
        *[round(statistics.median(seq), 3) for seq in (a, b, diffs)],
        sum(d > 0 for d in diffs),
        round(sum(a), 3),
        round(sum(b), 3),
    )


def describe(rows, key):
    values = sorted(r[key] for r in rows)
    print(
        key,
        len(rows),
        "median / max / >=300",
        round(statistics.median(values), 3),
        round(max(values), 3),
        sum(v >= 300 for v in values),
    )


def series(root, identity, traced):
    prefix = "" if traced else "plain-"
    wall = read(root / "times.json")
    assert set(wall) == {prefix + k for k in CHANNELS}
    assert all(len(v) == 8 and min(v) > 0 for v in wall.values())
    stats = {k: [] for k in CHANNELS}
    clicks = {k: [] for k in CHANNELS}
    for i in range(8):
        timings = []
        for channel in CHANNELS:
            path = root / f"p{i}-{prefix}{channel}"
            rows, workload, timing, metrics = validate(path, channel, traced)
            assert workload == identity
            timings.append(timing)
            clicks[channel].extend(rows)
            stats[channel].append(dict(metrics, wall=wall[prefix + channel][i]))
        assert compare(*timings)["workload"]["wall_change_pct"] is not None
    print(root.name)
    for key in ("wall", "pytest", "through", "setup", "close"):
        print(key, end=" ")
        paired(*[[s[key] for s in stats[c]] for c in CHANNELS])
    for key in ("step", "states", "pipe") if traced else ("step",):
        for c in CHANNELS:
            for label, group in (
                ("cold", [r for r in clicks[c] if r["first"] and r["index"] == 1]),
                ("warm", [r for r in clicks[c] if not r["first"] and r["index"] == 1]),
                ("cold-others", [r for r in clicks[c] if r["first"] and r["index"] > 1]),
                ("warm-others", [r for r in clicks[c] if not r["first"] and r["index"] > 1]),
            ):
                print(c, label, end=" ")
                describe(group, key)
    for c, rows in clicks.items():
        print(c, "long steps by position", Counter(r["index"] for r in rows if r["step"] >= 300))
        for first in (True, False):
            sums = defaultdict(float)
            for row in rows:
                if row["first"] == first:
                    sums[row["folder"], row["worker"], row["order"]] += row["step"]
            assert len(sums) == (32 if first else 64)
            print(c, "first", first, "four steps", round(statistics.median(sums.values()), 3))
    if traced:
        for c in CHANNELS:
            for r in clicks[c]:
                if r["states"] >= 300 and not (r["index"] == 1 and r["first"]):
                    print(
                        "other slow",
                        r["folder"],
                        r["worker"],
                        r["order"],
                        r["index"],
                        r["seq"],
                        r["states"],
                    )
    (root / "summary.json").write_text(json.dumps(dict(metrics=stats, clicks=clicks), indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    _, identity, _, _ = validate(root / "pilot", "shell", True)
    series(root / "traced", identity, True)
    if len(sys.argv) == 2:
        series(root / "stock", identity, False)
    else:
        assert sys.argv[2:] == ["traced-only"]
