"""Live counted-list parity controls for the opt-in Playwright experiment."""

from dataclasses import replace
from time import monotonic
from typing import Any

import pytest
from row_count_scan import (
    ENTRY,
    READY,
    TITLE,
    browser_engine,
    compact,
    fields,
    markup,
    queries,
    read,
)

from testence.assurance import POLICY_DIGEST, ui_steps
from testence.contracts import PlanSpec
from testence.dsl.steps import Actions, StepFailed
from testence.engine import row
from testence.engine.protocol import Target
from testence.evidence.writer import EvidenceWriter
from testence.export import LoadedRun
from testence.pytest_plugin import _TestContract


@pytest.fixture(scope="module")
def engine():
    with browser_engine() as active:
        yield active


@pytest.fixture
def page(engine):
    return engine.native_page()


@pytest.mark.parametrize("arm", [row.build_scan, compact])
@pytest.mark.parametrize(
    ("html", "failed"),
    [
        (markup(), set()),
        (markup(ENTRY + "<article class='entry'></article>"), {"count", "doc", "state", "sum"}),
        (markup(ENTRY.replace("<p>", "<p hidden>Wrong</p><p>")), {"state"}),
        (markup(ENTRY.replace("Ready", "Pending")), {"state"}),
        (markup("", ""), {"heading", "count", "doc", "state", "sum"}),
    ],
)
def test_bound_group_keeps_every_proof(engine, page, arm, html, failed, monkeypatch, tmp_path):
    checks = fields()
    rules = {
        c.assertion_id: dict(check=c.method, target=c.target.describe(), together="summary")
        for c in checks
    }
    plan = PlanSpec.from_dict(
        {
            "schema": "testence/planspec/2",
            "project_id": "audit",
            "id": "orders",
            "title": "Orders",
            "scenarios": [dict(id="list", title="List", claims=["listing"])],
            "claims": [dict(id="listing", statement="One visible order", oracles=["ui"])],
            "assertions": [
                dict(id=c.assertion_id, claim_id=c.claim_id, oracle="ui", expected=c.expected)
                for c in checks
            ],
            "x-testence-ui": rules,
        }
    )
    meta = _TestContract(plan, "plan.json", ("listing",), "list", {}).ledger_context()
    page.set_content(html)
    monkeypatch.setattr(row, "build_scan", arm)
    targets = {c.assertion_id: c.target for c in reversed(checks)}
    with EvidenceWriter(tmp_path, "orders", worker="", project_id="audit") as writer:
        writer.emit("run.start")
        writer.bind_test(
            "case",
            identity=dict(
                case_id="list", variant_id="default", attempt_id="1", proof_id="orders-list-1"
            ),
            plan=meta["plan"],
            claims=meta["claims"],
            assertions=meta["assertions"],
            test_digest="sha256:" + "a" * 64,
            policy_digest=POLICY_DIGEST,
            plan_digest=plan.digest,
        )
        writer.emit("test.start", test="case")
        ex = Actions(engine, writer, "case", plan=plan)
        if failed:
            with pytest.raises(StepFailed):
                ex.expect_together("summary", targets, timeout_ms=350)
        else:
            ex.expect_together("summary", targets, timeout_ms=1000)
        status = "failed" if failed else "passed"
        writer.emit("test.end", test="case", status=status)
        writer.emit("run.end", run_status=status, exit_code=int(bool(failed)))
    run = LoadedRun.from_directory(writer.run_dir)
    assert not run.integrity_errors
    assert [t.assurance for t in run.tests] == ["violated" if failed else "verified"]
    events = run.events
    observations = [e for e in events if e["kind"] == "assertion"]
    assert [e["assertion_id"] for e in observations] == list(rules)
    assert [e["outcome"] for e in observations] == [
        "failed" if key in failed else "passed" for key in rules
    ]
    assert set(ui_steps(events)) == set(rules)


@pytest.mark.parametrize("context", ["page", "frame", "shadow"])
@pytest.mark.parametrize(
    ("html", "flags"),
    [
        (markup(), READY),
        (markup("", ""), "row"),
        (markup(""), "row,v0"),
        (markup(ENTRY * 2), "d2,d3,d4,d5," + READY),
        (markup(ENTRY * 3), "d2,d3,d4,d5," + READY),
        (markup(ENTRY.replace("<article ", "<article hidden ") + ENTRY), "d2,d3,d4,d5," + READY),
        (markup(ENTRY + "<article class='entry'></article>"), "d2," + READY),
        (markup(ENTRY, TITLE + "<h1 hidden>Wrong</h1>"), "d1," + READY),
        (markup(ENTRY.replace("<p>", "<p hidden>Wrong</p><p>")), "d4," + READY),
        (markup(ENTRY.replace("<p>", "<p hidden>")), "row,v0,v1,v2,v4"),
        (markup(ENTRY.replace("Ready", "<span hidden>Ready</span>")), "row,v0,v1,v2,v4"),
        (markup(ENTRY.replace("Ready", "Pending")), "row,v0,v1,v2,v4"),
        (markup(ENTRY.replace("Ready", "Re<span>ady</span>")), READY),
        (markup(ENTRY.replace("<strong>", "<strong style='opacity:0'>")), "row,v0,v1,v2,v3"),
    ],
)
def test_raw_flags_and_verdict(page, context, html, flags):
    if context == "frame":
        page.set_content("<iframe></iframe>")
        page.frames[1].set_content(html)
        scope = page.frame_locator("iframe")
    elif context == "shadow":
        page.set_content("<div id='host'></div>")
        page.evaluate(
            "html => {document.querySelector('#host').attachShadow({mode:'open'}).innerHTML=html}",
            html,
        )
        scope = page
    else:
        page.set_content(html)
        scope = page
    scans = queries(scope)
    for scan in scans:
        assert read(scan) == flags
    decoded = row.decode(flags, [1, 2, 3, 4, 5])
    assert (not any(decoded)) == (flags == READY)


@pytest.mark.parametrize("arm", [0, 1])
def test_fresh_results_on_the_same_locator(page, arm):
    page.set_content(markup())
    scan = queries(page)[arm]
    assert read(scan) == READY
    for html, expected in [
        (markup(ENTRY * 2), "d2,d3,d4,d5," + READY),
        (markup(ENTRY.replace("Ready", "Pending")), "row,v0,v1,v2,v4"),
        (markup(ENTRY.replace("Order", "Other")), "row,v0,v1,v3,v4"),
        (markup("", ""), "row"),
        (markup(), READY),
    ]:
        page.evaluate("html => {document.body.innerHTML=html}", html)
        assert read(scan) == expected


@pytest.mark.parametrize("arm", [0, 1])
@pytest.mark.parametrize("transition", ["ready", "replace", "split", "duplicate"])
def test_real_sampling_loop(page, arm, transition, monkeypatch):
    # Mutate only after a completed read, avoiding timer races in the control.
    first = markup(ENTRY.replace("Ready", "Pending"))
    second = markup(ENTRY.replace("Order", "Other"))
    html = {"ready": markup(), "replace": first, "split": first, "duplicate": markup(ENTRY * 2)}
    page.set_content(html[transition])
    scan = queries(page)[arm]
    observed = []
    costs: dict[str, Any] = {"op": "observe_together"}
    wait = page.wait_for_timeout

    def between(ms):
        observed.append(ms)
        if transition == "replace":
            page.evaluate("html => {document.body.innerHTML=html}", markup())
        if transition == "split":
            page.evaluate(
                "html => {document.body.innerHTML=html}", second if len(observed) % 2 else first
            )
        wait(ms)

    monkeypatch.setattr(page, "wait_for_timeout", between)
    actual = row.sample(
        page, scan, [1, 2, 3, 4, 5], monotonic() + 1, counted=True, count_index=1, record=costs
    )
    samples, changes, split = costs["row_samples"]
    assert costs["row_cost"][0] == len(observed)
    if transition == "ready":
        assert actual == [None] * 5 and not observed and samples == 1
    elif transition == "replace":
        assert actual == [None] * 5 and len(observed) == 1 and (samples, changes) == (2, 1)
    elif transition == "duplicate":
        assert actual == [None, "ambiguous", "ambiguous", "ambiguous", "ambiguous"] and samples > 1
    else:
        assert samples >= 2 and changes == samples - 1 and split == 1
        assert actual in (
            [None, None, None, "mismatch", None],
            [None, None, "mismatch", None, None],
        )


@pytest.mark.parametrize(
    "change", ["order", "duplicate", "position", "complex", "scope", "method", "count", "empty"]
)
def test_reject_out_of_scope_inputs(page, change):
    checks = fields()
    if change == "duplicate":
        checks[4] = checks[3]
    if change == "position":
        checks[3] = replace(checks[3], target=Target("css", "p", nth=0))
    if change == "complex":
        checks[3] = replace(checks[3], target=Target("css", "p:has(span)"))
    if change == "scope":
        checks[3] = replace(checks[3], target=Target("css", "p", within=Target("css", "article")))
    if change == "method":
        checks[0] = replace(checks[0], method="expect_visible")
    if change == "count":
        checks[1] = replace(checks[1], expected="2")
    if change == "empty":
        checks[3] = replace(checks[3], expected="")
    children = {c.target: page.locator(c.target.value) for c in checks}
    if change == "order":
        children = dict(reversed(list(children.items())))
    with pytest.raises(ValueError):
        compact(page, page.locator("html"), children, checks)
