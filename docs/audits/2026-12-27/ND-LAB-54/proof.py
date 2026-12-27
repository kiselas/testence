"""Check both the declarations and the actual fresh read for every catalog order."""

import hashlib
import json
import sys
from collections import defaultdict

from scale import HERE, check

sys.path.insert(0, str(HERE.parent / "ND-LAB-53"))
from contract import declarations, encode  # noqa: E402
from measure import IDS, orders, read_raw_run  # noqa: E402

CLAIMS = ("selection", "visible", "stored")


def approved(selection):
    return encode(
        [
            dict(id="a.visible", claim_id="visible", oracle="ui", required=True, expected="Saved"),
            dict(id="a.stored", claim_id="stored", oracle="api", required=True),
            dict(
                id="a.selection",
                claim_id="selection",
                oracle="ui",
                required=True,
                expected=selection,
            ),
        ]
    )


def evidence(rows, number, url, *, choice="12,54,93"):
    starts = [e for e in rows if e["kind"] == "step.start"]
    ends = [e for e in rows if e["kind"] == "step.end"]
    assert (
        [s["step"] for s in starts] == [f"s{i}" for i in range(1, 11)] == [e["step"] for e in ends]
    )
    assert [s["intent"] for s in starts[:3]] == [
        "open /form",
        "expect 'Pending' at testid='message'",
        "expect 'Empty' at testid='selection'",
    ]
    assert [s.get("operation", {}).get("method") for s in starts[3:]] == [
        "fill",
        "click",
        "click",
        "click",
        "expect_text",
        "click",
        "expect_text",
    ]
    assert all(
        not s["weakenings"] and s["seq"] < e["seq"] and e["status"] == "ok"
        for s, e in zip(starts, ends, strict=True)
    )
    assert all(x["seq"] < y["seq"] for x, y in zip(ends, starts[1:]))
    buttons = [ends[i]["fingerprint"] for i in (4, 5, 6, 8)]
    assert all(f and f["tag"] == f["role"] == "button" for f in buttons)
    assert [f["text"] for f in buttons] == [*(f"Add {n}" for n in choice.split(",")), "Save"]
    selection, visible, stored = [e for e in rows if e["kind"] == "assertion"]
    for item, label, text, i in (
        (selection, "selection", choice, 7),
        (visible, "message", "Saved", 9),
    ):
        target = f"testid='{label}'"
        assert starts[i]["seq"] < item["seq"] < ends[i]["seq"]
        assert item["oracle_kind"] == "ui" and item["step"] == starts[i]["step"]
        assert encode(item["expected"]) == encode(dict(target=target, text=text, exact=True))
        assert encode(item["actual"]) == encode(dict(target=target, matched=True))
    requests = [e for e in rows if e["kind"] == "api.request"]
    assert [(e["method"], e["url"], e["status"]) for e in requests] == [
        ("GET", url, 200),
        ("GET", url, 200),
        ("DELETE", url, 204),
        ("GET", url, 200),
    ]
    before, final, delete, empty = requests
    (oracle,) = [e for e in rows if e["kind"] == "oracle"]
    assert before["seq"] < starts[0]["seq"] and ends[-1]["seq"] < final["seq"] < oracle["seq"]
    assert oracle["seq"] < stored["seq"] < delete["seq"] < empty["seq"]
    assert before["response"]["body"] == empty["response"]["body"] == {"order": None}
    expected = {"order": f"order-{number}", "selection": choice}
    assert final["response"]["body"] == expected
    assert oracle["observation"]["attempts"] == 1 and oracle["ok"] is True
    for item in (oracle, stored):
        assert (
            item["oracle_kind"] == "api"
            and item["actual"] == item["expected"]["fields"] == expected
        )
    return [e["duration_ms"] for e in ends]


def inspect(path, n, channel, *, ids=IDS, read_node=None, details=None):
    traced = read_node is not None
    data = check(path, n, channel, traced=traced)
    choice = ",".join(map(str, ids))
    for name, file in (("test", "test_save.py"), ("plan", "plan.json")):
        assert data[name + "_sha256"] == hashlib.sha256((path / file).read_bytes()).hexdigest()
    if traced:
        clicks, identity, timing = orders(path, "eager", cases=n, ids=ids, read_node=read_node)
    else:
        clicks, identity, timing = orders(path, "plain-eager", cases=n, ids=ids)
    assert sorted(row["order"] for row in clicks if row["index"] == 1) == list(range(n))
    events = read_raw_run(path / "runs" / data["run_id"])
    names = [f"test_save.py::test_save[{i}]" for i in range(n)]
    bindings = declarations(
        events, approved(choice), nodes=names, project="session-scale", claims=CLAIMS
    )
    url = json.loads((path / "testence.json").read_bytes())["base_url"] + "/state"
    starts = defaultdict(list)
    by_proof = defaultdict(list)
    lifecycle = defaultdict(list)
    for e in events:
        if e["kind"] == "test.start":
            starts[e["worker"]].append(e)
        if e.get("proof_id"):
            by_proof[e["proof_id"]].append(e)
        phase = e.get("lifecycle_phase")
        if phase:
            assert e["ok"] is True
            lifecycle[phase].append(e)
    for phase in ("browser.worker_start", "browser.launch", "browser.worker_close"):
        assert len(lifecycle[phase]) == 4 and {e["worker"] for e in lifecycle[phase]} == set(starts)
    assert sum(e["kind"] == "api.request" for e in events) == 4 * n
    records = []
    for worker, tests in starts.items():
        for i, start in enumerate(tests):
            rows = by_proof[start["proof_id"]]
            assert all(e["worker"] == worker for e in rows)
            (end,) = [e for e in rows if e["kind"] == "test.end"]
            assert end["status"] == "passed"
            number = int(start["test"].split("[")[-1][:-1])
            steps = evidence(rows, number, url, choice=choice)
            phases = {}
            for e in rows:
                key = e.get("lifecycle_phase") or (
                    e.get("phase") if e["kind"] == "test.phase" else None
                )
                if key:
                    assert key not in phases
                    phases[key] = e["duration_ms"]
            records.append(
                dict(
                    worker=worker,
                    number=number,
                    position=i + 1,
                    left=len(tests) - i - 1,
                    attempt=end["duration_ms"],
                    setup=phases["setup"],
                    call=phases["call"],
                    teardown=phases["teardown"],
                    context=phases["context.create"],
                    page=phases["page.create"],
                    close=phases["context.close"],
                    nav=steps[0],
                    clicks=sum(steps[4:7]) + steps[8],
                    buttons=[*steps[4:7], steps[8]],
                    checks=steps[7] + steps[9],
                )
            )
    assert len(records) == n and sum(r["position"] == 1 for r in records) == 4
    metrics = dict(
        pytest=data["clock"]["pytest_ms"],
        through=data["clock"]["through_ci_ms"],
        startup=[e["duration_ms"] for e in lifecycle["browser.worker_start"]],
        shutdown=[e["duration_ms"] for e in lifecycle["browser.worker_close"]],
    )
    if details is not None:
        details.extend(clicks)
    return records, metrics, (identity, bindings), timing
