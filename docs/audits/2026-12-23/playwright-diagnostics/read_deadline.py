"""S8-326. Measure renderer work separately from the native receipt deadline."""

import json
import re
import sys
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

from read_cost import Checks, Read, build
from read_cost_bench import OK, PAGE, STATUS, check
from read_diagnostic import Deferred, after_match

from testence.assurance import ui_steps
from testence.engine import playwright_cdp as cdp
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

# Both variants execute the same synthetic CPU work right before reading
# the real diagnostic. All markup and costs are fixed by this lab.
CAPTURE = """el => {
    performance.mark('diag-start');
    const end = performance.now() + Number(el.dataset.cost);
    while (performance.now() < end) {}
    const fp = (__REAL__)(el);
    performance.mark('diag-end');
    return fp;
}""".replace("__REAL__", Deferred._CURRENT_FINGERPRINT)

# A mark at this point means the rendered-text predicate succeeded. Only
# the native API can confirm visibility and a strict match to Python.
MATCH = "return query(nodes[0], token.slice(1)) ? nodes : [];"
MARK = """if (!query(nodes[0], token.slice(1))) return [];
          performance.mark('rendered');
          return nodes;"""
assert cdp.SELECTOR.count(MATCH) == 1
assert Deferred._DIRECT_FINGERPRINT.count(Deferred._CURRENT_FINGERPRINT) == 1
SEPARATE = object()


class Probe(Deferred):
    selector = after_match(CAPTURE)
    _DIRECT_FINGERPRINT = Deferred._DIRECT_FINGERPRINT.replace(
        Deferred._CURRENT_FINGERPRINT, CAPTURE
    )

    def prepare(self, scope, locator, target, text):
        joint = build(scope, locator, target, text)
        if self.limited:
            matcher = re.compile(rf"^\s*{re.escape(text)}\s*$")
            self.solo = cdp.text_collection(
                scope, target, locator.filter(has_text=matcher), text, True
            )
            assert self.solo is not None
        return joint

    def _wait_for_node(self, locator, state, timeout_ms, *, text=False):
        if self.limited and isinstance(locator, Read):
            assert text and state == "visible"
            self.windows.append(timeout_ms)
            if len(self.windows) > 1:
                # The existing scheduler reached its next native read after
                # a timeout. No action, custom retry or second budget.
                super()._wait_for_node(self.solo, state, timeout_ms, text=True)
                locator.raw = SEPARATE
                return
        super()._wait_for_node(locator, state, timeout_ms, text=text)

    def decode(self, raw):
        # This token is local and can only follow successful native visibility.
        if raw is SEPARATE:
            return None
        return super().decode(raw)

    def _wait_for_visibility(self, *args, **kwargs):
        now = time.monotonic
        self.sent = now()
        try:
            super()._wait_for_visibility(*args, **kwargs)
            self.response = True
        finally:
            self.native = now()
        if self.late:
            # Inject a slow delivery after the wait, before _late_confirmation.
            time.sleep(0.240)


# Timeout, cost of each diagnostic, markup, expected normal verdict.
DUP = OK.replace('id="ok"', 'id="second"')
CASES = {
    "fast": (160, 0, OK, "passed"),
    "slow": (160, 240, OK, "passed"),
    "wrong": (160, 240, OK.replace("Ready", "Other"), "failed"),
    "hidden": (160, 240, OK.replace("Ready", "<b hidden>Ready</b>"), "failed"),
    "double": (160, 240, OK + DUP, "inconclusive"),
    "double-hidden": (160, 240, OK + DUP.replace("<p ", "<p hidden "), "inconclusive"),
    "late": (160, 0, OK, "failed"),
    "long": (1500, 115, OK, "passed"),
    "long-fast": (1500, 0, OK, "passed"),
}
ARMS = ("ordinary", "joint", "guard")
REPEATS = 3


def extended():
    global ARMS
    ARMS = ("ordinary", "joint", "limited")
    CASES.update(
        {
            "delayed": (1500, 115, OK.replace("Ready", "Other"), "passed"),
            "delayed-double": (1500, 115, OK.replace("Ready", "Other"), "inconclusive"),
            "missing": (550, 115, OK.replace("Ready", "Other"), "failed"),
            "overrun": (520, 580, OK, "passed"),
        }
    )


def expected(case, arm):
    # This is the predicted discrepancy, not an accepted UI result.
    if case == "overrun" and arm != "ordinary":
        return "failed"
    return "failed" if case == "slow" and arm == "joint" else CASES[case][-1]


def trial(engine, writer, store, case, arm, index):
    name = f"{case}:{arm}:{index}"
    budget, cost, body, _ = CASES[case]
    verdict = expected(case, arm)
    page = engine._require_page()
    page.set_content(PAGE + body.replace("<p ", f'<p data-cost="{cost}" '))
    engine.timeout_ms = budget
    engine.late = case == "late"
    engine.response = False
    engine.combined = arm == "joint" or (arm in ("guard", "limited") and budget >= 500)
    engine.limited = arm == "limited" and engine.combined
    engine.windows = []
    delivered = []

    def spy(record, limit, deadline, received):
        late = original(record, limit, deadline, received)
        assert limit == budget
        delivered.append(dict(ms=limit - 1000 * (deadline - received), late=late))
        return late

    original = cdp._late_confirmation
    actions = Checks(engine, writer, name, store)
    with (
        patch.object(cdp, "_late_confirmation", spy),
        patch("read_cost._late_confirmation", spy),
        patch("read_cost.build", engine.prepare),
    ):
        page.evaluate(
            """caseName => {
            performance.clearMarks();
            performance.mark('origin');
            if (caseName.startsWith('delayed')) setTimeout(() => {
                const p = document.querySelector('p');
                p.textContent = 'Ready';
                if (caseName === 'delayed-double') {
                    const copy = p.cloneNode(true);
                    copy.hidden = true;
                    copy.id = 'second';
                    p.after(copy);
                }
            }, 120);
        }""",
            case,
        )
        try:
            elapsed, calls = check(actions, outcome=verdict)
        finally:
            engine.solo = None
    # A timed-out driver can return while the renderer is still computing.
    # This out-of-band timing read also drains any unfinished diagnostic.
    marks = page.evaluate("""() => {
        const times = performance.getEntriesByType('mark');
        const origin = times.find(m => m.name === 'origin').startTime;
        return times.map(m => [m.name, m.startTime - origin]);
    }""")
    rendered = [ms for key, ms in marks if key == "rendered"]
    starts = [ms for key, ms in marks if key == "diag-start"]
    ends = [ms for key, ms in marks if key == "diag-end"]
    result = dict(
        name=name,
        verdict=verdict,
        combined=engine.combined,
        native_ms=(engine.native - engine.sent) * 1000,
        step_ms=elapsed,
        delivered=delivered,
        marks=marks,
        calls=calls,
        windows=engine.windows,
    )
    print(json.dumps(result), flush=True)
    assert len(starts) == len(ends)
    assert all(t - s >= cost - 1 for s, t in zip(starts, ends, strict=True))
    assert len(delivered) == int(engine.response)
    if verdict == "passed":
        assert len(delivered) == 1 and not delivered[0]["late"]
        assert rendered and starts and rendered[0] <= starts[0]
        if engine.limited and len(engine.windows) > 1:
            assert calls[0] == "getAttribute" and calls[-1] == "evaluateExpression"
            assert set(calls[1:-1]) == {"waitForSelector"}
            assert len(starts) in (1, 2)
            assert elapsed >= delivered[0]["ms"] + cost - 1
        elif engine.combined:
            assert set(calls) == {"getAttribute"}
        else:
            assert len(starts) == 1 and calls[-1] == "evaluateExpression"
            assert elapsed >= delivered[0]["ms"] + cost - 1
    elif case == "late":
        assert len(delivered) == 1 and delivered[0]["late"] and rendered
        assert len(starts) == int(engine.combined)
    elif case in ("slow", "overrun"):
        assert engine.combined and rendered and starts
        assert not delivered or delivered[0]["late"]
    else:
        assert not delivered and not starts and not rendered
    assert (store.get(name, "Status") is not None) == (verdict == "passed")
    return result


def verify(root):
    store = FingerprintStore(root / "memory.json", worker="")
    samples = json.loads((root / "samples.json").read_bytes())
    events = [json.loads(line) for line in (root / "steps/run.jsonl").read_bytes().splitlines()]
    names = {f"{c}:{a}:{i}" for c in CASES for a in ARMS for i in range(REPEATS)}
    assert len(samples) == len(names)
    assert {s["name"] for s in samples} == {e["test"] for e in events} == names
    fp = None
    discrepancies = []
    for sample in samples:
        name = sample["name"]
        case, arm, _ = name.split(":")
        group = [e for e in events if e["test"] == name]
        (assertion,) = [e for e in group if e["kind"] == "assertion"]
        (step,) = [e for e in group if e["kind"] == "step.end"]
        assert assertion["claim_id"] == "check" and assertion["assertion_id"] == "status"
        assert assertion["oracle_kind"] == "ui" and step["step"] == assertion["step"]
        assert step["operation"]["method"] == "expect_text"
        assert assertion["outcome"] == sample["verdict"] == expected(case, arm)
        if sample["verdict"] != CASES[case][-1]:
            assert CASES[case][-1] == "passed" and sample["verdict"] == "failed"
            discrepancies.append(name)
        if assertion["outcome"] == "passed":
            assert step["status"] == "ok" and step["operation"]["dispatch"] == "returned"
            assert list(ui_steps(group)) == ["status"]
            fp = fp or step["fingerprint"]
            assert fp["id"] == "ok" and fp == step["fingerprint"] == store.get(name, "Status")
        else:
            assert step["status"] == "fail" and step["operation"]["dispatch"] == "raised"
            assert not step.get("fingerprint") and store.get(name, "Status") is None
    print("Validated", len(names), "false negatives", discrepancies)
    for case in CASES:
        for arm in ARMS:
            rows = [s for s in samples if s["name"].startswith(f"{case}:{arm}:")]
            rendered = [
                ms for s in rows for ms in [t for k, t in s["marks"] if k == "rendered"][:1]
            ]
            receipt = [d["ms"] for s in rows for d in s["delivered"]]
            print(
                case,
                arm,
                expected(case, arm),
                "render",
                round(median(rendered), 2) if rendered else "-",
                "wait",
                round(median(s["native_ms"] for s in rows), 2),
                "receipt",
                round(median(receipt), 2) if receipt else "-",
                "step",
                round(median(s["step_ms"] for s in rows), 2),
                "captures",
                [sum(k == "diag-end" for k, _ in s["marks"]) for s in rows],
            )


def run(root):
    root.mkdir()
    engine = Probe(headed=False, timeout_ms=1500, debug_port=0, browser_channel="chromium")
    store = FingerprintStore(root / "memory.json", worker="")
    try:
        with patch.object(cdp, "SELECTOR", cdp.SELECTOR.replace(MATCH, MARK)):
            engine.start()
        page = engine._require_page()
        page.set_content(PAGE + OK)
        engine._locate(STATUS).wait_for(state="visible")
        print("Chromium", engine._browser.version, flush=True)
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
            samples = [
                trial(engine, w, store, case, arm, i)
                for i in range(REPEATS)
                for case in CASES
                for arm in ARMS[i:] + ARMS[:i]
            ]
        store.flush()
        (root / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
    finally:
        engine.stop()
    verify(root)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[2:] == ["--limited"]:
        extended()
    elif sys.argv[2:]:
        raise ValueError("Unexpected option")
    run(Path(sys.argv[1]))
