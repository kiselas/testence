"""Rotate three row markers independently of click order and catalog readiness."""

import argparse
import json
from collections import defaultdict
from importlib.metadata import version
from itertools import permutations
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError

from testence.assurance import ui_steps
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

# No external service. No selector read or pre-scroll between the fill and click.
APP = """<!doctype html><label>Title<input id="title"></label>
<output>Waiting</output><div id="fields"></div><main></main>
<script>
(() => {
    const [size, delay, fault] = CONFIG;
    const log = window.activity = [];
    const record = (kind, id, trusted) => log.push([kind, id, trusted, performance.now()]);
    const load = () => {
        let html = "";
        for (let i=0; i<size; i++) {
            html += '<article class="row"><div class="source"><span>Item '+i+'</span></div>'+
                '<button id="b'+i+'" data-item="'+i+'">Add</button></article>';
        }
        const list = document.querySelector("main");
        list.innerHTML = html;
        if (fault === "duplicate") list.append(list.firstElementChild.cloneNode(true));
        record("ready",size,null);
    };
    if (!delay) load();
    document.addEventListener("input", e => {
        record("input",e.target.id,e.isTrusted);
        if (delay && e.target.id === "title") setTimeout(load,delay);
    });
    document.addEventListener("click", e => {
        const original=e.target;
        record("click",original.id,e.isTrusted);
        if (!original.matches("button")) return;
        const id=original.dataset.item;
        const changed=original.cloneNode(true);
        changed.id="used"+id;
        changed.disabled=true;
        original.replaceWith(changed);
        document.getElementById("fields").insertAdjacentHTML("beforeend",
            '<label>Quantity '+id+'<input id="q'+id+'"></label>');
        if (fault !== "stale") document.querySelector("output").textContent =
            "Added "+(fault === "wrong" ? "999" : id);
    });
})();
</script>"""
OUTPUT = Target("css", "output")
ARMS = ("native", "single")
SIZES = (10, 100, 500)
DELAYS = (0, 30)


def button(item):
    row = Target("css", f'.row:has(.source span:text-is("Item {item}"))')
    return Target("role", "button", name="Add", exact=True, within=row)


def setup(engine, size, delay, fault=""):
    page = engine.native_page()
    page.goto("about:blank")
    page.set_content(APP.replace("CONFIG", json.dumps([size, delay, fault])))
    assert engine._scope is page and not engine._tracing
    return page


def receipt(actions, item):
    actions.expect_text(
        OUTPUT,
        f"Added {item}",
        exact=True,
        unique=True,
        claim_id="row",
        assertion_id=f"added-{item}",
    )


def controls(engine, writer, arm):
    for fault in ("duplicate", "stale", "wrong"):
        page = setup(engine, 10, 0, fault)
        ex = Actions(engine, writer, f"control-{arm}-{fault}")
        try:
            ex.click(button(0))
            receipt(ex, 0)
        except StepFailed as exc:
            if fault == "duplicate":
                assert isinstance(exc.__cause__, PlaywrightError)
                assert "strict mode violation" in str(exc.__cause__)
            else:
                assert isinstance(exc.__cause__, AssertionError)
                assert ex.last_failure is not None and ex.last_failure.target == OUTPUT
        else:
            raise AssertionError(f"Missed {fault}")
        events = page.evaluate("window.activity")
        assert [e[:3] for e in events if e[0] == "click"] == (
            [] if fault == "duplicate" else [["click", "b0", True]]
        )


def observe(engine, writer, name, size, delay, order):
    page = setup(engine, size, delay)
    actions = Actions(engine, writer, name)
    first = len(engine.wait_ledger())
    expected = [["input", "title", True]]
    steps = []
    start = perf_counter_ns()
    actions.fill(Target("label", "Title"), "Menu")
    for item in order:
        begin = perf_counter_ns()
        actions.click(button(item))
        after = perf_counter_ns()
        receipt(actions, item)
        actions.fill(Target("label", f"Quantity {item}", exact=True), str(item + 1))
        end = perf_counter_ns()
        expected.extend([["click", f"b{item}", True], ["input", f"q{item}", True]])
        steps.append(dict(item=item, click_ns=after - begin, cycle_ns=end - begin))
    flow = perf_counter_ns() - start
    # Page timing is relative to the document. Never subtract a host timestamp.
    log = page.evaluate("window.activity")
    assert [r[:3] for r in log if r[0] != "ready"] == expected
    (ready,) = [r[3] for r in log if r[0] == "ready" and r[1] == size]
    (title,) = [r[3] for r in log if r[1] == "title"]
    assert log[0][0] == ("input" if delay else "ready") and log[1][0] == (
        "ready" if delay else "input"
    )
    assert len(log) == 8 and all(a[3] <= b[3] for a, b in zip(log, log[1:]))
    assert page.locator("main button:disabled").evaluate_all(
        "buttons => buttons.map(b => b.id)"
    ) == [f"used{i}" for i in sorted(order)]
    assert page.locator("#fields input").evaluate_all("els => els.map(el => [el.id,el.value])") == [
        [f"q{i}", str(i + 1)] for i in order
    ]
    calls = [w for w in engine.wait_ledger()[first:] if w["op"].startswith("click")]
    for item, call in zip(steps, calls, strict=True):
        assert call["op"] == "click" and call["ok"] is True
        item["engine_ms"] = call["ms"]
    return dict(
        flow_ns=flow,
        steps=steps,
        ready_minus_title_ms=ready - title,
        first_click_after_ready_ms=log[2][3] - ready,
    )


def schedule(reverse):
    for size in reversed(SIZES) if reverse else SIZES:
        orders = list(permutations((0, size // 2, size - 1)))
        for delay in reversed(DELAYS) if reverse else DELAYS:
            for index in range(-1, 12):
                order = orders[index % 6]
                pair = f"{size}-{delay}-{index}"
                flip = (index % 6 + index // 6 + int(reverse)) % 2
                for arm in reversed(ARMS) if flip else ARMS:
                    yield f"{pair}-{arm}", pair, index, size, delay, order, arm


def verify(root, reverse):
    events = defaultdict(list)
    for line in (root / "steps/run.jsonl").read_bytes().splitlines():
        event = json.loads(line)
        events[event["test"]].append(event)
    data = json.loads((root / "samples.json").read_bytes())
    for arm in ARMS:
        for fault in ("duplicate", "stale", "wrong"):
            group = events.pop(f"control-{arm}-{fault}")
            ends = [e for e in group if e["kind"] == "step.end"]
            assert [e["status"] for e in ends] == (
                ["fail"] if fault == "duplicate" else ["ok", "fail"]
            )
            checks = [e for e in group if e["kind"] == "assertion"]
            assert [e["outcome"] for e in checks] == ([] if fault == "duplicate" else ["failed"])
    assert list(events) == list(data) == [case[0] for case in schedule(reverse)]
    by_position = defaultdict(list)
    by_item = defaultdict(list)
    cells = defaultdict(list)
    readiness = defaultdict(list)
    flow = defaultdict(list)
    for name, _, index, size, delay, order, arm in schedule(reverse):
        sample = data[name]
        endpoints = [e for e in events[name] if e["kind"] == "step.end"]
        assert [e["operation"]["method"] for e in endpoints] == ["fill"] + [
            "click",
            "expect_text",
            "fill",
        ] * 3
        assert all(
            e["status"] == "ok" and e["operation"]["dispatch"] == "returned" for e in endpoints
        )
        assert not any(e.get("weakenings") for e in events[name])
        expected = [f"added-{i}" for i in order]
        checks = [e for e in events[name] if e["kind"] == "assertion"]
        assert [e["assertion_id"] for e in checks] == list(ui_steps(events[name])) == expected
        assert all(e["claim_id"] == "row" and e["outcome"] == "passed" for e in checks)
        assert endpoints[0]["fingerprint"]["id"] == "title"
        assert endpoints[0]["fingerprint"]["text"] == ""
        lag = sample["ready_minus_title_ms"]
        assert (lag >= 0 if delay else lag <= 0) and sample["first_click_after_ready_ms"] >= 0
        assert sample["flow_ns"] >= sum(step["cycle_ns"] for step in sample["steps"])
        if index >= 0:
            flow[size, delay, arm].append(sample["flow_ns"] / 1e6)
            readiness[size, delay, arm].append((lag, sample["first_click_after_ready_ms"]))
        for pos, (item, step) in enumerate(zip(order, sample["steps"], strict=True)):
            click, result, filled = endpoints[1 + 3 * pos : 4 + 3 * pos]
            assert step["item"] == item and click["fingerprint"]["id"] == f"used{item}"
            assert (
                result["fingerprint"]["text"] == checks[pos]["expected"]["text"] == f"Added {item}"
            )
            assert filled["fingerprint"]["id"] == f"q{item}" and filled["fingerprint"]["text"] == ""
            us = click["fingerprint_read_us"]
            assert type(us) is int and us >= 0
            assert us / 1000 + step["engine_ms"] <= click["duration_ms"] + 0.101
            assert 0 < step["click_ns"] <= step["cycle_ns"]
            assert click["duration_ms"] <= step["click_ns"] / 1e6 + 0.051
            if index >= 0:
                row = (step["engine_ms"], us / 1000, step["click_ns"] / 1e6, step["cycle_ns"] / 1e6)
                by_position[size, delay, arm, pos + 1].append(row)
                by_item[size, delay, arm, item].append(row)
                cells[size, delay, arm, pos + 1, item].append(row)
    assert len(cells) == len(SIZES) * len(DELAYS) * len(ARMS) * 9
    assert all(len(group) == 4 for group in cells.values())
    for arm_key, pairs in sorted(readiness.items()):
        print(
            "page",
            arm_key,
            "median_ms ready_minus_title/first_click_after_ready",
            *[round(median(v), 3) for v in zip(*pairs, strict=True)],
        )
    for label, table in (("position", by_position), ("item", by_item)):
        for key, rows in sorted(table.items()):
            assert len(rows) == 12
            print(
                label,
                key,
                "median_ms engine/read/action_step/cycle",
                *[round(median(v), 3) for v in zip(*rows, strict=True)],
            )
    for size in SIZES:
        for delay in DELAYS:
            base, current = (flow[size, delay, a] for a in ARMS)
            assert len(base) == len(current) == 12
            print(
                "flow",
                size,
                delay,
                "saved_pct",
                round(100 * (1 - sum(current) / sum(base)), 3),
                "wins",
                sum(b < a for a, b in zip(base, current, strict=True)),
            )


def run(root, reverse):
    if not __debug__ or version("playwright") != "1.62.0":
        raise RuntimeError("Enable assertions and use Playwright 1.62.0")
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1500)
    samples = {}
    try:
        engine.start()
        page = engine.native_page()
        assert engine._scope is page and not engine._tracing
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
            for arm in ARMS:
                grammar = outcome_snapshot._OWNER if arm == "single" else outcome_snapshot._LIST
                with patch.object(outcome_snapshot, "_OWNER", grammar):
                    target = button(0)
                    planned = outcome_snapshot.scoped_row(
                        page, engine._locate(target), target, engine._locate
                    )
                    assert (planned is not None) == (arm == "single")
                    controls(engine, writer, arm)
            for name, _, _, size, delay, order, arm in schedule(reverse):
                grammar = outcome_snapshot._OWNER if arm == "single" else outcome_snapshot._LIST
                with patch.object(outcome_snapshot, "_OWNER", grammar):
                    samples[name] = observe(engine, writer, name, size, delay, order)
    finally:
        engine.stop()
    (root / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
    verify(root, reverse)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.output, args.reverse)
