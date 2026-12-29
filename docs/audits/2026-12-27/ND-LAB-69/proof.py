"""Exercise false field approvals under the complete four-worker order contract."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-66"))
import scoped  # noqa: E402

REV = {"old": "9f0456a", "new": scoped.orders.trial.ROOT}
FAULTS = {
    "hidden": """next.style.opacity="0";
        next.checkVisibility=()=>true;
        receipt.replaceWith(next);""",
    "replacement": """next.style.transform="scale(0)";
        next.getBoundingClientRect=()=>({width:200,height:20});
        receipt.replaceWith(next);""",
    "getter": """const tag=document.createElement("script");
        tag.textContent='const HTMLInputElement=class {static [Symbol.hasInstance](el){return el.localName==="input"} get type(){return "text"} get value(){return "filed"}}';
        document.head.append(tag);
        next.value="draft";
        receipt.replaceWith(next);""",
    "duplicate": """const tag=document.createElement("script");
        tag.textContent='const Document=class {querySelectorAll(selector){return [window.document.querySelector("section input.receipt")]}}';
        document.head.append(tag);
        const duplicate=next.cloneNode();
        duplicate.hidden=true;
        duplicate.id="duplicate";
        receipt.replaceWith(next,duplicate);""",
}


def run(root, rev, name, n, fault):
    def customize(bench):
        scoped.customize(bench)
        if fault != "clean":
            assert bench.FORM.count("receipt.replaceWith(next);") == 1
            bench.FORM = bench.FORM.replace("receipt.replaceWith(next);", FAULTS[fault])

    scoped.orders.run(root, REV[rev], name, int(n), False, "clean", customize=customize)


def rejected(events, fault, url):
    first = events[0]
    for e in events:
        assert e["kind"] not in ("oracle", "native.used")
        for key in (
            "run_id",
            "worker",
            "attempt_id",
            "proof_id",
            "test",
            "variant_id",
            "parameters",
            "case_id",
            "plan_digest",
            "test_digest",
            "policy_digest",
        ):
            assert first[key] and e[key] == first[key]
    assert first["case_id"] == "save" and first["run_id"] == f"session-{fault}-new"
    starts = [e for e in events if e["kind"] == "step.start"]
    ends = [e for e in events if e["kind"] == "step.end"]
    assert [s["target"] for s in starts] == [
        None,
        "testid='message'",
        scoped.FIELD,
        "role='textbox' name='Order'" + scoped.orders.SCOPE,
        "role='button' name='Save'" + scoped.orders.SCOPE,
        scoped.FIELD,
    ]
    last = 0
    for start, end in zip(starts, ends, strict=True):
        assert start["step"] == end["step"] and start["weakenings"] == []
        assert last < start["seq"] < end["seq"]
        last = end["seq"]
        if "operation" in end:
            assert start["operation"] == dict(end["operation"], dispatch="not_called")
    assert [s["step"] for s in ends] == [f"s{i}" for i in range(1, 7)]
    assert [s["status"] for s in ends] == ["ok"] * 5 + ["fail"]
    for end, method in zip(
        ends[2:], ("expect_value", "fill", "click", "expect_value"), strict=True
    ):
        assert end["operation"] == dict(
            method=method,
            producer="testence.dsl.steps.Actions." + method,
            engine_type="testence.engine.playwright_cdp.PlaywrightCdpEngine",
            dispatch="raised" if end["step"] == "s6" else "returned",
        )
    before, after = [e for e in events if e["kind"] == "assertion"]
    for e, step in ((before, "s3"), (after, "s6")):
        assert (e["claim_id"], e["oracle_kind"], e["step"]) == ("field", "ui", step)
        assert e["expected"] == dict(
            target=scoped.FIELD, exact=True, visible=True, value_from_plan=True
        )
    assert starts[2]["seq"] < before["seq"] and starts[5]["seq"] < after["seq"]
    assert before["actual"] == dict(target=scoped.FIELD, matched=True, visible=True)
    reason = {
        "duplicate": "multiple controls match the target",
        "getter": "visible field value not confirmed (different)",
    }.get(fault, "visible field value not confirmed (hidden)")
    assert after["actual"] == {"error": f"expect_value {scoped.FIELD}: {reason}"}
    api = [e for e in events if e["kind"] == "api.request"]
    assert [(r["method"], r["status"], r["url"]) for r in api] == [
        ("GET", 200, url + "/state"),
        ("DELETE", 204, url + "/state"),
        ("GET", 200, url + "/state"),
    ]
    assert api[0]["response"]["body"] == api[2]["response"]["body"] == {"order": None}
    assert (
        api[0]["seq"]
        < before["seq"]
        < ends[2]["seq"]
        < ends[3]["seq"]
        < ends[4]["seq"]
        < after["seq"]
        < ends[5]["seq"]
        < api[1]["seq"]
        < api[2]["seq"]
    )
    return first["variant_id"]


def damaged(root):
    base = scoped.base
    base.FIELD = scoped.FIELD
    base.INTENTS[2] = base.INTENTS[5] = f"expect exact visible value at {scoped.FIELD}"
    base.negative(root, revisions=("new",))
    for fault in FAULTS:
        old = root / f"{fault}-old"
        new = root / f"{fault}-new"
        receipt = base.read(old / "result.json")
        assert receipt["form_checks"] == receipt["verified"] == receipt["variants"] == 4
        assert (
            receipt["pytest"] == receipt["ci"] == 0 and receipt["run_id"] == "session-" + old.name
        )
        url = base.read(old / "testence.json")["base_url"]
        rows = [
            base.verify(events, url, inline=False, remounted=True)
            for events in base.attempts(old / "runs" / receipt["run_id"])
        ]
        assert sorted(r["number"] for r in rows) == list(range(4))
        for filename in ("test_save.py", "plan.json", "conftest.py"):
            assert (old / filename).read_bytes() == (new / filename).read_bytes()
        new_url = base.read(new / "testence.json")["base_url"]
        rejected_ids = [
            rejected(events, fault, new_url)
            for events in base.attempts(new / "runs" / f"session-{fault}-new")
        ]
        assert len(set(rejected_ids)) == len(rejected_ids) == 4
        assert set(rejected_ids) == {r["variant"] for r in rows}
        tail = (root / f"{fault}-new.log").read_text().splitlines()
        (counts,) = [
            json.loads(line.removeprefix("requests "))
            for line in tail
            if line.startswith("requests ")
        ]
        assert counts == {
            "POST /login": 4,
            "GET /form": 4,
            "POST /save": 4,
            "GET /state": 8,
            "DELETE /state": 4,
        }
        print(old.name, "false approvals", len(rows), "new", counts)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        scoped.compare(folder, script=__file__)
    elif sys.argv[2] == "report":
        scoped.report(folder)
    elif sys.argv[2] == "damaged":
        damaged(folder)
    else:
        run(folder, *sys.argv[2:])
