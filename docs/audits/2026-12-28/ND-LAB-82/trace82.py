"""Join spans and RPCs. Require a fresh selector bootstrap only on a new document."""

import json
from pathlib import Path


def read(path: Path):
    return json.loads(path.read_bytes())


def load(path, worker):
    node = read(path / worker)
    local = read(path / f"python-{worker}.json")["calls"]
    remote = node["calls"]
    assert [r[:2] for r in local] == [r[:2] for r in remote]
    assert len({r[0] for r in remote}) == len(remote)
    labels = read(path / f"{worker}.eval")
    cdp = node["cdp"]
    assert [r[0] for r in labels] == [r[0] for r in cdp if r[1] == "Runtime.evaluate"]
    assert len({r[0] for r in cdp}) == len(cdp)
    assert all(r[3] >= r[2] for r in cdp)
    return local, {r[0]: r for r in remote}, cdp, {i: (ctx, kind) for i, ctx, kind in labels}


def detail(path, number, trace, scan):
    spans = read(path / f"spans-{number}.json")
    calls, remote, cdp, labels = trace
    starts = [s[2] / 1e6 for s in spans if s[0] == "step.start"]
    ends = [s[1] / 1e6 for s in spans if s[0] == "step.end"]
    assert len(starts) == len(ends) == 8
    for step, (begin, end) in enumerate(zip(starts, ends, strict=True), start=1):
        block = [r for r in calls if begin <= r[2] <= end]
        assert block and all(len(r) == 5 and r[4] <= end for r in block)
        inner = []
        for key, method, s, _, t in block:
            _, name, a, b = remote[key]
            assert name == method and b - a <= t - s + 0.001
            inner.extend((method, row) for row in cdp if a <= row[2] < b)
        boot = [
            (method, labels[r[0]], r[3] - r[2]) for method, r in inner if r[1] == "Runtime.evaluate"
        ]
        if step not in (2, 4, 5, 8):
            assert not boot
            continue
        assert all(not r[5] for _, r in inner)
        (check,) = [s for s in spans if s[0] == "expect_text" and begin <= s[1] / 1e6 <= end]
        (finger,) = [
            s for s in spans if s[0] == "element_fingerprint" and begin <= s[1] / 1e6 <= end
        ]
        assert check[3] and finger[3] and check[2] <= finger[1]
        assert block[-1][1] == ("getAttribute" if scan else "evaluateExpression")
        assert finger[1] / 1e6 <= block[-1][2] <= block[-1][4] <= finger[2] / 1e6
        assert all(r[1] == "waitForSelector" for r in block[:-1])
        searches = [r for _, r in inner if r[4] == "querySelectorAll"]
        assert searches
        expected = []
        if step in (2, 4):
            expected = [("waitForSelector", "selector"), ("waitForSelector", "utility")]
            assert boot[0][1][0] == boot[1][1][0]
            if not scan:
                expected.append(("evaluateExpression", "utility"))
                assert boot[2][1][0] != boot[0][1][0]
        assert [(method, kind) for method, (_, kind), _ in boot] == expected
        yield dict(
            step=step,
            check=(check[2] - check[1]) / 1e6,
            fp=(finger[2] - finger[1]) / 1e6,
            injected=boot[0][2] if boot else 0,
            utility=boot[1][2] if boot else 0,
            extra=boot[2][2] if len(boot) == 3 else 0,
            query=searches[0][3] - searches[0][2],
            before=searches[0][2] - remote[block[0][0]][2],
        )
