"""Cross-check declarations, receipts, strict transition, fresh fingerprint and times."""

import json
import sys
from pathlib import Path
from statistics import median

from trace82 import detail, load, read

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.timing import compare
from testence.timing import load as timing
from testence.ui_policy import ui_plan_errors_batch

HASHES = {
    "test": "90a0aeb8767f54bf07b455cbf64ff9fd7f075d92fe6a30ba80179a67fcbf5e90",
    "plan": "776e17bc6aeff89dffe17f9a26ca9a0231dead0299189d028fc9ef0b1f7911d5",
    "variant": "6bcee947e72c0d63ea4bdda8057ca2dde8d8226e6e0cbdf2b830faac339a5c54",
}
FORM = {
    "small": "a2acc61200037d41158e3d0faddedc5d06c46e03bb390d6f743b7c19d720a048",
    "large": "7295006ccc81e4b65c31032859154e8fc064d1175fea50b00c6b64ff0cca3087",
}
TEXT = {2: "Preview", 4: "Pending", 5: "Pending", 8: "Saved"}
IDS = ["a.preview", "a.loaded", "a.pending", "a.visible", "a.stored"]


def order(rows, number):
    steps = [e for e in rows if e["kind"] == "step.end"]
    assert [e["step"] for e in steps] == [f"s{i}" for i in range(1, 9)]
    assert all(e["status"] == "ok" for e in steps)
    ops = [e["operation"] for e in steps if "operation" in e]
    assert [op["method"] for op in ops] == ["expect_text"] * 3 + ["fill", "click", "expect_text"]
    assert len({op["browser_context"] for op in ops}) == 1 and ops[0]["browser_context"]
    checks = [e for e in rows if e["kind"] == "assertion"]
    assert [e["assertion_id"] for e in checks] == IDS
    assert [e["oracle_kind"] for e in checks] == ["ui"] * 4 + ["api"]
    assert all(e["outcome"] == "passed" for e in checks)
    for check, (step, text) in zip(checks[:4], TEXT.items(), strict=True):
        assert check["step"] == f"s{step}" and check["expected"] == dict(
            target="testid='message'", text=text, exact=True
        )
        assert steps[step - 1]["fingerprint"] == dict(
            tag="output",
            role=None,
            ariaLabel=None,
            testid="message",
            text=text,
            id=None,
            classes=[],
        )
    requests = [e for e in rows if e["kind"] == "api.request"]
    assert [(e["method"], e["status"]) for e in requests] == [
        ("GET", 200),
        ("GET", 200),
        ("DELETE", 204),
        ("GET", 200),
    ]
    value = dict(order=f"order-{number}")
    assert requests[1]["response"]["body"] == value == checks[-1]["expected"]["fields"]
    (note,) = [e for e in rows if "form_integrity" in e]
    assert (
        note["kind"] == "note"
        and note["form_integrity"] == "ok"
        and type(note["form_check_us"]) is int
    )
    assert (
        steps[-1]["seq"]
        < requests[1]["seq"]
        < checks[-1]["seq"]
        < requests[2]["seq"]
        < requests[3]["seq"]
        < note["seq"]
    )
    result = {f"s{i}": s["duration_ms"] for i, s in enumerate(steps, 1)}
    result["steps"] = sum(result.values())
    result["attempt"] = next(e["duration_ms"] for e in rows if e["kind"] == "test.end")
    return result


def cell(path, probe, size, scan):
    result = read(path / "result.json")
    assert result["run_id"] == "session-" + path.name and result["pytest"] == result["ci"] == 0
    assert result["verified"] == result["variants"] == 32
    assert all(result[label + "_sha256"] == digest for label, digest in HASHES.items())
    assert result["channel"] == "chromium-headless-shell"
    assert read(path / "integrity.json") == dict(
        previews=32,
        form=FORM[size],
        preview="64b6d6b9953c75ac13a20415333e32e2f2b05b1d2f7d9d6199c4c85e337b8277",
    )
    root = path / "runs" / result["run_id"]
    plan = load_plan(path / "plan.json")
    run = LoadedRun.from_events(read_raw_run(root), root)
    assert not run.integrity_errors and ui_plan_errors_batch(run, [plan, plan]) == [[], []]
    assert all(t.assurance == "verified" and not t.reruns for t in run.tests)
    workers = {f"gw{i}" for i in range(4)}
    for w in workers:
        assert (path / f"{w}.browser").read_text() == "chrome-headless-shell.exe"
    traces = {w: load(path, w) for w in workers} if probe else {}
    groups = {t.proof_id: [] for t in run.tests}
    for e in run.events:
        if e.get("proof_id") in groups:
            groups[e["proof_id"]].append(e)
    items = {}
    for rows in groups.values():
        (head,) = [e for e in rows if e["kind"] == "test.start"]
        n = int(head["nodeid"].split("[")[-1][:-1])
        assert n not in items
        data = order(rows, n)
        if probe:
            info = list(detail(path, n, traces[head["worker"]], scan))
            assert [r["step"] for r in info] == list(TEXT)
            for r in info:
                data.update({f"{k}{r['step']}": v for k, v in r.items() if k != "step"})
        items[n] = data
    assert set(items) == set(range(32))
    return dict(
        items=items, pytest=result["clock"]["pytest_ms"], through=result["clock"]["through_ci_ms"]
    ), timing(root, include_workload=True)


def report(folder, probe, size):
    times = read(folder / "times.json")
    count = 2 if probe else 4
    pairs = []
    for i in range(count):
        pair = []
        clock = []
        for arm in ("base", "scan"):
            name = f"p{i}-{arm}"
            item, ts = cell(folder / name, probe, size, arm == "scan")
            item["process"] = times[name] * 1000
            pair.append(item)
            clock.append(ts)
        doc = compare(*clock)["workload"]
        assert doc["wall_change_pct"] is not None and not doc["differences"], doc
        assert all(
            doc[k]["verified"] == 32
            and doc[k]["confirmed"] == doc[k]["required"] == 160
            and doc[k]["workers"] == 4
            and not doc[k]["issues"]
            for k in ("before", "after")
        )
        pairs.append(pair)
    (folder / "details.json").write_text(json.dumps(pairs))
    print(folder.name, len(pairs))
    for k in [*pairs[0][0]["items"][0], "pytest", "through", "process"]:

        def sample(item):
            return item[k] if k in item else median([order[k] for order in item["items"].values()])

        a, b = zip(*[(sample(x), sample(y)) for x, y in pairs], strict=True)
        delta = [y - x for x, y in zip(a, b, strict=True)]
        print(k, *[round(x, 3) for x in (median(a), median(b), median(delta), *delta)])


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    mode = sys.argv[2]
    assert mode in ("stock", "probe")
    for size in ("small", "large"):
        report(root / f"{mode}-{size}", mode == "probe", size)
