"""Separate first and subsequent clicks per worker. No extra browser calls."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-78"))
from report78 import HASHES, base, cell, combine, stats  # noqa: E402


def clicks(folder, name, probe):
    path = folder / name
    assert cell(folder, name)[0][:3] == HASHES
    groups = {f"gw{i}": [] for i in range(4)}
    for rows in base.attempts(path / "runs" / f"session-{name}"):
        worker = rows[0]["worker"]
        (event,) = [e for e in rows if e["kind"] == "test.waits"]
        w = event["by_op"]["click"]
        assert w["n"] == w["outcomes"]["ok"]["n"] == 1
        steps = [e["duration_ms"] for e in rows if e["kind"] == "step.end"]
        groups[worker].append(
            dict(
                seq=rows[0]["seq"],
                number=base.NUMBERS[rows[0]["parameters"]["number"]],
                worker=worker,
                name=name,
                s4=steps[3],
                click=w["ms"],
                pending=steps[1],
                s45=sum(steps[3:5]),
            )
        )
    for worker, batch in groups.items():
        assert batch
        batch.sort(key=lambda r: r["seq"])
        if probe:
            calls, node, cdp = combine(path, worker)
            rpc = [r for r in calls if r[1] == "click"]
            pages = [r for r in calls if r[1] == "newPage"]
            assert len(rpc) == len(batch) == len(pages)
            # Bound the Node-to-host offset from all enclosing Python calls.
            lo = max(a - node[k][2] for k, _, a, _, _ in calls)
            hi = min(b - node[k][3] for k, _, _, _, b in calls)
            assert lo <= hi
        for i, row in enumerate(batch):
            row["first"] = i == 0
            if probe:
                k, _, a, _, b = rpc[i]
                assert pages[i][4] <= a and (i + 1 == len(batch) or b <= pages[i + 1][2])
                start, end = node[k][2:]
                assert row["click"] >= b - a - 0.1
                commands = [(s, t, tag) for _, _, s, t, tag, err in cdp if start <= s < end]
                spans = base.read(path / f"spans-{row['number']}.json")
                step_start = [s[2] for s in spans if s[0] == "step.start"][3] / 1e6
                step_end = [s[1] for s in spans if s[0] == "step.end"][3] / 1e6
                assert step_start <= a <= b <= step_end
                ((qs, qe),) = [(s, t) for s, t, tag in commands if tag == "querySelectorAll"]
                (pressed,) = [s for s, t, tag in commands if tag == "mousePressed"]
                (released,) = [s for s, t, tag in commands if tag == "mouseReleased"]
                states = [(s, t) for s, t, tag in commands if tag == "checkElementStates"]
                assert (
                    states
                    and start
                    <= qs
                    <= qe
                    <= states[0][0]
                    <= states[-1][1]
                    <= pressed
                    <= released
                    <= end
                )
                row.update(
                    id=k,
                    page=pages[i][4] - pages[i][2],
                    before=states[0][0] - start,
                    lookup=qe - qs,
                    checks=len(states),
                    state=states[-1][1] - states[0][0],
                    latest_start=states[0][0] + hi,
                    earliest_end=states[-1][1] + lo,
                    uncertainty=hi - lo,
                    point=pressed - states[-1][1],
                    after=end - pressed,
                    driver=end - start,
                    outside=b - a - (end - start),
                )
            yield row


def report(folder, names, probe):
    data = [r for name in names for r in clicks(folder, name, probe)]
    assert len(data) == 32 * len(names)
    for first in (True, False):
        rows = [r for r in data if r["first"] == first]
        keys = ["pending", "click", "s4", "s45"]
        if probe:
            keys += [
                "page",
                "lookup",
                "before",
                "checks",
                "state",
                "point",
                "after",
                "driver",
                "outside",
            ]
        print(
            folder.name,
            names[0].split("-")[-1],
            first,
            len(rows),
            {k: stats([r[k] for r in rows]) for k in keys},
        )
        print("slowest", max(rows, key=lambda r: r["click"]))
    if probe:
        for name in names:
            initial = [r for r in data if r["first"] and r["name"] == name]
            assert len(initial) == 4 and all(r["checks"] == 1 for r in initial)
            overlap = min(r["earliest_end"] for r in initial) - max(
                r["latest_start"] for r in initial
            )
            print(
                name,
                "first state overlap lower bound",
                round(max(0, overlap), 3),
                "clock interval",
                round(max(r["uncertainty"] for r in initial), 3),
            )
    return data


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "pilot":
        values = report(root / "pilot", ["p0-candidate"], True)
    else:
        assert mode in ("stock", "archive")
        archived = mode == "archive"
        series = Path(sys.argv[3]).resolve() if archived else root
        prefix = "probe" if archived else "stock"
        pairs = 2 if archived else 4
        values = []
        for size in ("small", "large"):
            for arm in ("base", "candidate"):
                values.extend(
                    dict(r, size=size, arm=arm)
                    for r in report(
                        series / f"{prefix}-{size}", [f"p{i}-{arm}" for i in range(pairs)], archived
                    )
                )
    (root / f"{mode}-clicks.json").write_text(json.dumps(values))
