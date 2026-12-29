"""Time public action workflows with real evidence and a replaced synthetic row."""

import argparse
import json
import statistics
import tempfile
from pathlib import Path

from probe import tick
from rows import LABEL, LIST, OWNER, PAGE, TARGETS, task

from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

SETUP = """mode=>{
    window.scrollTo(0,0);
    window.hits=[];
    window.updated=false;
    statusNode.textContent="Pending";
    const sibling=document.querySelector(".report-columns > div:first-child li .status-pill");
    sibling.textContent="Pending";
    for (const button of document.querySelectorAll("button")) {
        button.textContent="Refresh";
        button.onclick=()=>{
            hits.push(button.closest("li")===chosen);
            setTimeout(()=>{
                if(mode==="neighbor") sibling.textContent="Ready";
                else if(mode==="two_states") {
                    const ready=statusNode.cloneNode(true);
                    ready.textContent="Ready";
                    chosen.append(ready);
                }
                else {
                    const copy=chosen.cloneNode(true);
                    copy.querySelector(".status-pill").textContent="Ready";
                    if(mode!=="duplicate") chosen.remove();
                    if(window.wasFirst) list.append(copy);
                    else list.prepend(copy);
                }
                window.updated=true;
            },350);
        };
    }
    window.wasFirst=chosen===list.firstElementChild;
    void statusNode.offsetWidth;
}"""
POST = """mode=>{
    const current=list.querySelectorAll('[data-kind="chosen"]');
    const sibling=document.querySelector(".report-columns > div:first-child li .status-pill");
    if(hits.length!==1 || !hits[0] || !updated) return false;
    if(mode==="neighbor") return chosen.isConnected && statusNode.innerText==="Pending"
        && sibling.innerText==="Ready";
    if(mode==="duplicate") return current.length===2 && chosen.isConnected;
    if(mode==="two_states") return chosen.isConnected && statusNode.innerText==="Pending"
        && chosen.querySelectorAll(".status-pill").length===2;
    return current.length===1 && !chosen.isConnected
        && current[0]===(wasFirst?list.lastElementChild:list.firstElementChild)
        && current[0].querySelector(".status-pill").innerText==="Ready";
}"""


def exercise(engine, page, cdp, n, index, name, mode):
    assert page.evaluate(PAGE, [n, index]) == n
    page.evaluate(SETUP, mode)
    owner = OWNER if name == "heading" else LIST
    heading, state = TARGETS[name]
    button = Target("role", "button", name="Refresh", within=owner)
    with tempfile.TemporaryDirectory() as directory:
        writer = EvidenceWriter(Path(directory), worker="")
        try:
            ex = Actions(engine, writer, "report-refresh")
            before = task(cdp)
            start = tick()
            ex.expect_visible(owner)
            ex.expect_text(heading, LABEL, assertion_id="before", claim_id="identity")
            ex.expect_text(state, "Pending", assertion_id="pending", claim_id="state")
            ex.click(button)
            try:
                ex.expect_text(state, "Ready", assertion_id="ready", claim_id="state")
                ex.expect_visible(owner, assertion_id="one-row", claim_id="identity")
                ex.expect_visible(state, assertion_id="one-state", claim_id="state")
            except StepFailed as exc:
                if mode == "neighbor":
                    assert isinstance(exc.__cause__, AssertionError)
                elif mode in ("duplicate", "two_states"):
                    assert "strict mode violation" in str(exc)
                else:
                    raise
            else:
                assert mode == "replace"
                ex.expect_text(heading, LABEL, assertion_id="after", claim_id="identity")
            elapsed = tick() - start
            work = task(cdp) - before
        finally:
            writer.close()
        assert page.evaluate(POST, mode)
        events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
        steps = [e["status"] for e in events if e["kind"] == "step.end"]
        passed = {"replace": 8, "neighbor": 4, "duplicate": 5, "two_states": 6}[mode]
        assert steps == ["ok"] * passed + ([] if mode == "replace" else ["fail"])
        bindings = [
            (e["assertion_id"], e["claim_id"], e["oracle_kind"], e["outcome"])
            for e in events
            if e["kind"] == "assertion"
        ]
        expected = [
            ("before", "identity", "ui", "passed"),
            ("pending", "state", "ui", "passed"),
            ("ready", "state", "ui", "failed" if mode == "neighbor" else "passed"),
        ]
        if mode != "neighbor":
            expected.append(
                ("one-row", "identity", "ui", "inconclusive" if mode == "duplicate" else "passed")
            )
        if mode in ("two_states", "replace"):
            expected.append(
                ("one-state", "state", "ui", "inconclusive" if mode == "two_states" else "passed")
            )
        if mode == "replace":
            expected.append(("after", "identity", "ui", "passed"))
        assert bindings == expected, bindings
    return elapsed, work


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, timeout_ms=2000, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        cdp = engine._context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        for name in TARGETS:
            for mode in ("replace", "neighbor", "duplicate", "two_states"):
                exercise(engine, page, cdp, 4, 1, name, mode)
            print(name, "controls passed", flush=True)
        with args.out.open("x", encoding="utf-8") as stream:
            for n in (1000, 50, 1) if args.reverse else (1, 50, 1000):
                group = []
                for i in range(9):
                    index = (0, n // 2, n - 1)[i // 3]
                    names = list(TARGETS)
                    names = names[i % 3 :] + names[: i % 3]
                    if args.reverse:
                        names.reverse()
                    for name in names:
                        elapsed, work = exercise(engine, page, cdp, n, index, name, "replace")
                        row = dict(
                            n=n,
                            index=index,
                            i=i,
                            name=name,
                            ms=elapsed,
                            task=work,
                            reverse=args.reverse,
                        )
                        print(json.dumps(row), file=stream, flush=True)
                        group.append(row)
                for name in TARGETS:
                    arm = [r for r in group if r["name"] == name]
                    ms = [r["ms"] for r in arm]
                    print(
                        n,
                        name,
                        len(ms),
                        *[
                            round(v, 2)
                            for v in (
                                sum(ms),
                                statistics.median(ms),
                                max(ms),
                                sum(r["task"] for r in arm),
                            )
                        ],
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
