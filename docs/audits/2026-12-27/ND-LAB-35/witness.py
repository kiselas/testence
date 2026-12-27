"""Verify the synthetic command payload, including the target, before discarding it."""

import json
import re
import sys
from bisect import bisect_left
from pathlib import Path
from unittest.mock import patch

from lookup import BASE, VERSIONS, Engine, controls
from playwright._impl._transport import PipeTransport

phases = controls.checks.phases


def attribute(begin, inner, end):
    selector = " >> internal:or=".join(
        ("testence_scan=" + begin, json.dumps(inner), json.dumps("testence_scan=" + end))
    )
    return ("getAttribute", dict(selector=selector, name="data-scan", strict=True))


def plan(row, step, script):
    value = f"box {row['direction']} {row['i'] + 1} {row['fault']}"
    if step == 2:
        label = json.dumps("Единица продажи")
        selector = f'fieldset[data-line="{row["i"] % row["n"]}"] >> internal:label={label}s'
        return [
            ("fill", dict(selector=selector, value=value, strict=True, force=False)),
            (
                "evalOnSelectorAll",
                dict(
                    selector=selector,
                    expression=Engine._FIRST_FINGERPRINT,
                    arg={"value": {"v": "null"}, "handles": []},
                ),
            ),
        ]
    if step == 34:
        target = 'internal:role=button[name="Сохранить"s]'
        return [
            ("click", dict(selector=target, strict=True, force=False)),
            attribute("start", target + " >> nth=0 >> testence_scan=fingerprint", "end"),
        ]
    if step == 3:
        target, text = "#unit", f"{row['key']} {value}"
    elif step == 35:
        target, text = "#result", f"Сохранено {row['key']} {value}"
    else:
        assert 4 <= step <= 33
        target, text = f"#preview{step - 4}", f"{step - 4} {value}"
    matcher = r"/^\s*" + re.escape(text) + r"\s*$/"
    add = f"{target} >> internal:has-text={matcher} >> testence_rendered=add"
    finish = "testence_rendered=fx" + json.dumps(text, ensure_ascii=False)
    selector = " >> internal:or=".join(
        ("testence_rendered=start", json.dumps(add), json.dumps(finish))
    )
    poll = dict(selector=selector, strict=True, state="visible", omitReturnValue=True)
    ops = [("waitForSelector", poll)]
    if not (step == 35 and row["fault"] == "wrong-ui"):
        arg = {"value": {"a": [{"v": "null"}, {"s": target}], "id": 1}, "handles": []}
        ops.append(("evaluateExpression", dict(expression=script, arg=arg)))
    else:
        ops.append(attribute("preview", "#result >> testence_scan=match", "summary"))
    return ops


def verify(group, expected, key):
    wait = expected[0][0] == "waitForSelector"
    assert len(group) >= len(expected) and (wait or len(group) == len(expected)), key
    for (rid, method, params), (op, wanted) in zip(
        group, [expected[0]] * (len(group) - len(expected)) + expected, strict=True
    ):
        assert op == method, (key, rid, method)
        assert params.keys() == wanted.keys(), (key, rid, op, params.keys())
        for field, value in wanted.items():
            assert type(params[field]) is type(value) and params[field] == value, (
                key,
                rid,
                op,
                field,
            )
        if op == "evaluateExpression":
            assert type(params["arg"]["value"]["id"]) is int


def challenge(group, wanted, key):
    method = group[0][1]
    if method == "fill":
        edits = [(0, "value", "old"), (0, "selector", "#unit1"), (0, "force", True)]
    elif method == "click":
        edits = [
            (0, "selector", "button"),
            (0, "force", True),
            (0, "strict", 1),
            (0, "trial", True),
        ]
    else:
        edits = [
            (0, "selector", "#preview0"),
            (0, "strict", False),
            (0, "state", "attached"),
            (-1, "arg", plan(dict(n=2, i=0, direction=0, fault="ok"), 4, BASE)[1][1]["arg"]),
            (-1, "expression", "() => fetch('/synthetic')"),
        ]
    for index, field, replacement in edits:
        changed = list(group)
        rid, op, params = changed[index]
        changed[index] = (rid, op, dict(params, **{field: replacement}))
        try:
            verify(changed, wanted, key)
        except AssertionError:
            continue
        raise AssertionError((key, field))
    return len(edits)


def inspect(path, raw, mode, reverse):
    py = phases.read(path / "python.json")
    cases = phases.lines(path / "cycles.jsonl")
    starts = [r[2] for r in py["calls"]]
    assert len(cases) == 48 and starts == sorted(starts)
    result = []
    count = 0
    for pos, (a, b) in enumerate(zip(py["steps"][::2], py["steps"][1::2], strict=True)):
        row = cases[pos // 35]
        k = pos % 35 + 1
        key = [row["case"], f"s{k}"]
        assert a[:2] == b[:2] == key and row["variant"] == row["arm"] ^ reverse
        if k == 1:
            continue
        i, j = (bisect_left(starts, t) for t in (a[4], b[3]))
        calls = py["calls"][i:j]
        script = (BASE, VERSIONS[mode])[row["variant"]]
        wanted = plan(row, k, script)
        group = [(rid, op, raw[rid]) for rid, op, *_ in calls]
        verify(group, wanted, key)
        if row["case"] == "ok-0-0-1" and k in (2, 33, 34):
            count += challenge(group, wanted, key)
        result.append([*key, [r[0] for r in group]])
    assert count == 12 and len(result) == 48 * 34
    print("wire", len(result), sum(len(x[2]) for x in result), "rejected", count)
    with (path / "validated.json").open("x", encoding="utf-8") as out:
        json.dump(result, out)


def measure(root, mode, size, reverse):
    raw = {}
    send = PipeTransport.send

    def witness(pipe, message):
        if message["method"] in {
            "waitForSelector",
            "fill",
            "click",
            "evaluateExpression",
            "getAttribute",
            "evalOnSelectorAll",
        }:
            assert message["id"] not in raw
            raw[message["id"]] = message["params"]
        return send(pipe, message)

    with (
        patch.object(PipeTransport, "send", witness),
        patch.object(Engine, "_DIRECT_FINGERPRINT", VERSIONS[mode]),
    ):
        controls.measure(root, size, reverse, mode, BASE)
    inspect(root / f"{mode}{size}-{reverse}Wire", raw, mode, reverse)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, mode, size, reverse = sys.argv[1:]
    assert mode in VERSIONS and size in ("2", "100") and reverse in ("0", "1")
    measure(Path(root).resolve(), mode, int(size), int(reverse))
