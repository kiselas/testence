"""Opt-in timing of real Testence clicks on local synthetic pages. No product claims."""

import argparse
import json
import math
import statistics
import time
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.assurance import ui_steps
from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

RESULT = Target("testid", "result")
BUTTON = Target("role", "button", name="Open dishes")
CONTROL = ("disabled", "covered", "moving", "removed", "ambiguous")
SCENARIOS = ("local", "prior-read", "navigation")
BUTTON_HTML = '<button data-testid="dishes" class="before" onclick="show()">Open dishes</button>'


def pages(root):
    initial = '<output data-testid="result" id="statusText">Waiting</output>'
    after = '<output data-testid="result" id="statusText">Dishes open</output>'
    home = """<script>function show() {
        document.querySelector('button').className='after';
        document.querySelector('output').textContent='Dishes open';
    }</script>"""
    html = {
        "local": BUTTON_HTML + initial + home,
        "navigation": BUTTON_HTML
        + initial
        + "<script>function show(){location.href='dishes.html'}</script>",
        "dishes": BUTTON_HTML.replace("before", "after") + after,
        "disabled": BUTTON_HTML.replace("<button", "<button disabled") + initial + home,
        "covered": BUTTON_HTML
        + initial
        + home
        + '<div style="position:fixed;inset:0 0 auto;height:36px;background:#eee"></div>',
        "ambiguous": BUTTON_HTML * 2 + initial + home,
        "moving": BUTTON_HTML
        + initial
        + home
        + """<script>
            let x=0;
            function move() {
                document.querySelector('button').style.transform='translateX('+(x++ % 80)+'px)';
                requestAnimationFrame(move);
            }
            move();</script>""",
        "removed": BUTTON_HTML
        + initial
        + home
        + """<button data-testid="remove"
            onclick="document.querySelector('button').remove()">Remove</button>""",
    }
    for name, body in html.items():
        (root / f"{name}.html").write_text(
            "<!doctype html><meta charset=utf-8><style>output {display:block;margin-top:64px}</style>"
            + body,
            encoding="utf-8",
        )


@contextmanager
def observe(actions, enabled):
    elapsed = Counter()
    depth = 0

    def wrap(original, label):
        def measured(*args, **kwargs):
            nonlocal depth
            if depth:
                return original(*args, **kwargs)
            depth += 1
            start = time.perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                elapsed[label] += time.perf_counter_ns() - start
                depth -= 1

        return measured

    with ExitStack() as stack:
        if enabled:
            for obj, name, label in (
                (actions.engine, "_locate", "locate"),
                (Locator, "click", "playwright"),
                (actions, "_fingerprint", "fingerprint"),
                (actions.writer, "emit", "write"),
            ):
                stack.enter_context(patch.object(obj, name, wrap(getattr(obj, name), label)))
        yield elapsed


def sample(root, engine, writer, case, name, enabled):
    actions = Actions(engine, writer, case)
    page = "local" if name == "prior-read" else name
    actions.goto((root / f"{page}.html").as_uri())
    actions.expect_text(RESULT, "Waiting")
    prior = 0
    if name == "prior-read":
        # Isolate a first role snapshot in this document. Keep both reads
        # real and charge the first one separately to the overall budget.
        started = time.perf_counter_ns()
        fp = engine.element_fingerprint(BUTTON)
        prior = time.perf_counter_ns() - started
        assert fp["testid"] == "dishes" and fp["classes"] == ["before"]
    if name == "removed":
        actions.expect_visible(BUTTON)
        actions.click(Target("testid", "remove"))
        actions.expect_count(BUTTON, 0)
    if name == "ambiguous":
        actions.expect_count(BUTTON, 2)
    if name == "disabled":
        actions.expect_disabled(BUTTON)
    negative = name in CONTROL
    with observe(actions, enabled) as costs:
        start = time.perf_counter_ns()
        try:
            actions.click(BUTTON)
        except StepFailed as exc:
            if not negative:
                raise
            if name == "ambiguous":
                assert "strict mode violation" in str(exc.cause)
            else:
                assert isinstance(exc.cause, PlaywrightTimeout)
                if name != "removed":
                    reason = {
                        "disabled": "not enabled",
                        "covered": "intercepts pointer events",
                        "moving": "not stable",
                    }[name]
                    assert reason in str(exc.cause), name
        else:
            assert not negative, name
        click = time.perf_counter_ns() - start
    actions.expect_text(
        RESULT, "Waiting" if negative else "Dishes open", assertion_id="state", claim_id="dishes"
    )
    total = time.perf_counter_ns() - start
    if enabled and not negative:
        assert set(costs) == {"locate", "playwright", "fingerprint", "write"}
        costs["other"] = click - sum(costs.values())
        assert costs["other"] >= 0
    if prior:
        costs["prior"] = prior
        costs["including_prior"] = total + prior
    return dict(
        case=case, scenario=name, measured=enabled, click=click, through_result=total, **costs
    )


def validate(path, rows):
    events = defaultdict(list)
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            events[event["test"]].append(event)
    assert set(events) == {row["case"] for row in rows}
    signatures = {}
    for row in rows:
        case, name = row["case"], row["scenario"]
        group = events[case]
        assert list(ui_steps(group)) == ["state"]
        (check,) = [e for e in group if e["kind"] == "assertion"]
        assert check["outcome"] == "passed" and check["claim_id"] == "dishes"
        assert check["expected"]["text"] == ("Waiting" if name in CONTROL else "Dishes open")
        (start,) = [
            e
            for e in group
            if e["kind"] == "step.start"
            and e.get("target") == BUTTON.describe()
            and e.get("operation", {}).get("method") == "click"
        ]
        assert start["weakenings"] == []
        (end,) = [e for e in group if e["kind"] == "step.end" and e["step"] == start["step"]]
        assert start["seq"] < end["seq"] < check["seq"]
        assert start["operation"]["dispatch"] == "not_called"
        assert end["operation"] == {
            **start["operation"],
            "dispatch": "raised" if name in CONTROL else "returned",
        }
        if name in CONTROL:
            assert end["status"] == "fail"
        else:
            fp = end["fingerprint"]
            assert end["status"] == "ok" and fp["testid"] == "dishes" and fp["classes"] == ["after"]
            signature = (fp, check["expected"], check["actual"], end["operation"])
            assert signatures.setdefault("dishes", signature) == signature


def report(rows):
    for name in SCENARIOS:
        arms = []
        for measured in (False, True):
            group = [
                r
                for r in rows
                if r["scenario"] == name
                and r["measured"] == measured
                and not r["case"].startswith("warm")
            ]
            print(name, "profile" if measured else "plain", len(group))
            arms.append(group)
            for key in (
                "locate",
                "playwright",
                "fingerprint",
                "write",
                "other",
                "click",
                "through_result",
                "prior",
                "including_prior",
            ):
                if key in group[0]:
                    times = sorted(r[key] / 1e6 for r in group)
                    print(
                        key,
                        round(statistics.median(times), 3),
                        round(times[math.ceil(0.95 * len(times)) - 1], 3),
                    )
        for key in ("click", "through_result"):
            deltas = [(b[key] - a[key]) / 1e6 for a, b in zip(*arms, strict=True)]
            print(name, key, "paired profile minus plain ms", round(statistics.median(deltas), 3))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=30)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.out.resolve()
    pages(root)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = []
    engine.start()
    try:
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
            for i in range(-1, args.pairs):
                offset = i % len(SCENARIOS)
                for name in SCENARIOS[offset:] + SCENARIOS[:offset]:
                    for measured in (True, False) if (i // 2) % 2 else (False, True):
                        case = f"{'warm' if i < 0 else 'run'}-{name}-{i}-{int(measured)}"
                        rows.append(sample(root, engine, writer, case, name, measured))
            for name in CONTROL:
                for measured in (False, True):
                    rows.append(
                        sample(root, engine, writer, f"{name}-{int(measured)}", name, measured)
                    )
    finally:
        engine.stop()
    validate(root / "steps/run.jsonl", rows)
    (root / "times.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("controls", len(CONTROL) * 2, "validated", len(rows))
    report(rows)


if __name__ == "__main__":
    main()
