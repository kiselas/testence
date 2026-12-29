"""Link all four real clicks per order to the RPC, CDP and document timelines."""

import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

from testence.metrics import read_raw_run
from testence.timing import compare, load

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-26/ND-LAB-25"))
from phases import align, read  # noqa: E402

IDS = (12, 54, 93)
TARGETS = [f"css='#catalog > .dish{n} > button'" for n in IDS] + ["role='button' name='Save'"]


def trace(py, node):
    lo, hi = align(py, node)
    cdp = node["cdp"]
    assert len({c[0] for c in cdp}) == len(cdp)
    assert [r[2] for r in cdp] == sorted(r[2] for r in cdp)
    assert all(r[2] <= r[3] for r in cdp)
    clicks = []
    for cmd, remote in zip(py["calls"], node["calls"], strict=True):
        if cmd[1] != "click":
            continue
        _, _, start, _, end = cmd
        key, _, a, b = remote
        inside = [r for r in cdp if a <= r[2] < b]
        assert all(r[5] is False for r in inside)
        (states,) = [r for r in inside if r[4] == "checkElementStates"]
        mouse = [r for r in inside if r[1] == "Input.dispatchMouseEvent"]
        assert [r[4] for r in mouse] == ["mouseMoved", "mousePressed", "mouseReleased"]
        queries = [r for r in inside if r[4] == "querySelectorAll"]
        assert queries and queries[-1][3] <= states[2] <= states[3] <= mouse[0][2]
        assert all(r[3] <= b for r in mouse)
        gaps = [y[2] - x[3] for x, y in zip(queries, queries[1:])]
        assert all(v >= 0 for v in gaps)
        clicks.append(
            dict(
                rpc_id=key,
                wire=end - start,
                rpc=b - a,
                pipe=(end - start) - (b - a),
                error=(hi - lo) / 2,
                seek=states[2] - a,
                states=states[3] - states[2],
                after=b - states[3],
                until_mouse=mouse[0][2] - states[3],
                mouse=mouse[-1][3] - mouse[0][2],
                mouse_sum=sum(r[3] - r[2] for r in mouse),
                mouse_tail=max(r[3] for r in mouse) - mouse[-1][3],
                finish=b - mouse[-1][3],
                queries=len(queries),
                gaps=gaps,
                query=sum(r[3] - r[2] for r in queries),
                last=queries[-1][2] - a,
                pressed=[t - a for t in mouse[1][2:4]],
                window=[mouse[2][2], b],
            )
        )
    assert len(clicks) % 4 == 0
    assert len(node["frames"]) == len(clicks) // 4 * 3
    assert len(node["network"]) == len(clicks) // 4 * 2
    for i in range(len(clicks) // 4):
        req, resp = node["network"][2 * i : 2 * i + 2]
        save = clicks[4 * i + 3]
        assert len(req) == 2 and len(resp) == 4 and save["window"][0] <= req[0] <= resp[0]
    return clicks


def marks(triple, events, delay, *, ids=IDS):
    previous = None
    common = None
    for dish, row, event in zip(ids, triple, events, strict=True):
        seen, trusted, visible, down, click, data = event
        assert trusted is visible is True
        assert row["window"][0] <= seen <= row["window"][1]
        item, inserted, start, planned = data
        assert item == dish and planned == delay
        assert all(math.isfinite(v) and v > 0 for v in (start, inserted, down, click))
        assert max(inserted, start) <= down <= click
        assert (inserted < start) == (delay == 0)
        if previous is not None:
            assert previous < down and common == data[1:]
        common = data[1:]
        previous = click
        # The document's pointerdown is bracketed by the mousePressed request
        # and reply. Project a duration, never subtract two different clocks.
        lower, upper = [t - (down - inserted) for t in row["pressed"]]
        row.update(
            attachment=inserted - start,
            down=down - start,
            lag_low=row["last"] - upper,
            lag_high=row["last"] - lower,
        )


def orders(path, mode, *, read_node=read, cases=12, ids=IDS):
    assert ids in (IDS, IDS[::-1])
    targets = TARGETS if ids == IDS else [*TARGETS[2::-1], TARGETS[-1]]
    result = read(path / "result.json")
    assert result["run_id"] == "session-" + path.name
    assert (
        result["verified"] == result["variants"] == cases and result["pytest"] == result["ci"] == 0
    )
    assert result["counts"] == {
        "GET /form": cases,
        "POST /login": cases,
        "POST /save": cases,
        "DELETE /state": cases,
        "GET /state": 3 * cases,
    }
    source = path / "runs" / result["run_id"]
    ledger = read_raw_run(source)
    assert not any(e["kind"] == "ledger.damage" for e in ledger)
    starts = [e for e in ledger if e["kind"] == "test.start"]
    assert len(starts) == len({e["proof_id"] for e in starts}) == cases
    assert {e["worker"] for e in starts} == {f"gw{i}" for i in range(4)}
    assert Counter(e["kind"] for e in ledger)["assertion"] == 3 * cases
    captured = not mode.startswith("plain-")
    by_proof = {e["proof_id"]: [] for e in starts}
    for event in ledger:
        proof = event.get("proof_id")
        if proof in by_proof:
            by_proof[proof].append(event)
    output = []
    for worker in sorted({e["worker"] for e in starts}):
        local = [e for e in starts if e["worker"] == worker]
        if captured:
            node = read_node(path / f"node-{worker}.json")
            details = trace(read(path / f"python-{worker}.json"), node)
            assert len(details) == len(local) * 4
        for i, start in enumerate(local):
            rows = by_proof[start["proof_id"]]
            assert [
                (e["claim_id"], e["assertion_id"], e["outcome"])
                for e in rows
                if e["kind"] == "assertion"
            ] == [(s, "a." + s, "passed") for s in ("selection", "visible", "stored")]
            selected = [r for r in rows if (r.get("operation") or {}).get("method") == "click"]
            assert len(selected) == 2 * len(TARGETS)
            begin, end = selected[::2], selected[1::2]
            assert [r["target"] for r in begin] == targets
            (waits,) = [r["by_op"] for r in rows if r["kind"] == "test.waits"]
            assert "click(fast)" not in waits and waits["click"]["n"] == 4
            assert waits["click"]["outcomes"] == {"ok": {"n": 4, "ms": waits["click"]["ms"]}}
            number = int(start["test"].split("[")[-1][:-1])
            delay = 0 if mode.endswith("eager") else (18, 36, 70)[number % 3]
            four = details[4 * i : 4 * i + 4] if captured else [{} for _ in range(4)]
            if captured:
                marks(four[:3], node["frames"][3 * i : 3 * i + 3], delay, ids=ids)
                assert sum(r["wire"] for r in four) <= waits["click"]["ms"] + 0.1
            for index, (left, right, row) in enumerate(zip(begin, end, four, strict=True), 1):
                assert left["kind"] == "step.start" and not left.get("weakenings")
                assert right["kind"] == "step.end" and right["step"] == left["step"]
                assert right["status"] == "ok" and right["operation"]["dispatch"] == "returned"
                assert right["duration_ms"] + 0.1 >= row.get("wire", 0)
                row.update(
                    mode=mode,
                    worker=worker,
                    order=number,
                    index=index,
                    delay=delay,
                    folder=path.name,
                    first=i == 0,
                    step=right["duration_ms"],
                    seq=right["seq"],
                )
                output.append(row)
    assert len(output) == 4 * cases
    identity = [result[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")]
    return output, identity, load(source, include_workload=True)


def median(rows, key):
    return round(statistics.median(r[key] for r in rows), 3)


def report(rows):
    for delay in (0, 18, 36, 70):
        group = [r for r in rows if r["delay"] == delay]
        for j in (1, 2, 3):
            block = [r for r in group if r["index"] == j]
            print(
                delay,
                j,
                len(block),
                {
                    k: median(block, k)
                    for k in ("step", "rpc", "seek", "query", "states", "mouse", "pipe")
                    if k in block[0]
                },
            )
            if "queries" not in block[0]:
                continue
            print("probes", Counter(r["queries"] for r in block))
            if j == 1:
                for n in sorted({r["queries"] for r in block}):
                    batch = [r for r in block if r["queries"] == n]
                    print(
                        n,
                        "probes",
                        len(batch),
                        {
                            k: median(batch, k)
                            for k in ("attachment", "seek", "states", "down", "lag_low", "lag_high")
                        },
                        "gaps",
                        [
                            round(statistics.median(r["gaps"][i] for r in batch), 2)
                            for i in range(n - 1)
                        ],
                    )
        assert all(
            [r["index"] for r in group[i : i + 4]] == [1, 2, 3, 4] for i in range(0, len(group), 4)
        )
        for first in (True, False):
            sample = [r for r in group if r["index"] == 1 and r["first"] == first]
            print(
                "first" if first else "rest",
                len(sample),
                {
                    k: median(sample, k)
                    for k in ("step", "seek", "states", "lag_low", "lag_high")
                    if k in sample[0]
                },
            )
        triples = [group[i : i + 3] for i in range(0, len(group), 4)]
        for key in ("step", "seek", "states", "rpc"):
            if key in group[0]:
                extra = [a[key] - (b[key] + c[key]) / 2 for a, b, c in triples]
                print("delta", key, round(statistics.median(extra), 3), sum(x > 0 for x in extra))


def series(root):
    times = read(root / "times.json")
    assert len(times) == 2 and all(len(v) == 6 for v in times.values())
    rows = []
    ref = None
    for i in range(6):
        pair = []
        for mode in times:
            batch, identity, timing = orders(root / f"p{i}-{mode}", mode)
            if ref is None:
                ref = identity
            assert ref == identity
            rows.extend(batch)
            pair.append(timing)
        assert compare(*pair)["workload"]["wall_change_pct"] is not None
    eager, late = [v for k, v in sorted(times.items())]
    print(
        root.name,
        "median",
        statistics.median(eager),
        statistics.median(late),
        "sum",
        sum(eager),
        sum(late),
        "median late-eager",
        statistics.median(b - a for a, b in zip(eager, late, strict=True)),
    )
    (root / "summary.json").write_text(json.dumps(rows, indent=2))
    report(rows)
    return ref


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 2:
        raise RuntimeError("Enable assertions and pass a series")
    groups = [series(Path(p)) for p in sys.argv[1:]]
    assert all(g == groups[0] for g in groups)
