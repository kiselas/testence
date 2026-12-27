"""Synthetic step, assertion and clock corruptions. No browser required."""

import pytest
from poll_context import align, cohorts, read_steps

KEY = ("c", "v", "s3")


def sample(case="c", proof="p", offset=0):
    base = dict(
        worker="w",
        project_id="demo",
        case_id=case,
        variant_id="v",
        attempt_id=1,
        proof_id=proof,
        plan_digest="plan",
        test_digest="test",
        policy_digest="policy",
        run_id="run",
    )
    events = []

    def emit(kind, **kwargs):
        events.append(dict(base, kind=kind, seq=offset + len(events) + 1, **kwargs))

    emit("test.start")
    emit("step.start", step="s1", depth=0)
    emit("step.start", step="s2", depth=1)
    emit("step.end", step="s2", depth=1, status="ok", children=0, operation={"method": "click"})
    emit("step.end", step="s1", depth=0, status="ok", children=1)
    emit("step.start", step="s3", depth=0)
    emit(
        "assertion",
        step="s3",
        oracle_kind="ui",
        outcome="passed",
        assertion_id="visible",
        claim_id="result",
        source="ui",
        expected=dict(exact=True, text="Order saved", target="status"),
        actual=dict(matched=True, target="status"),
        diff=None,
    )
    emit(
        "step.end",
        step="s3",
        depth=0,
        status="ok",
        children=0,
        operation=dict(method="expect_text", dispatch="returned"),
    )
    emit("test.end")
    clocks = [
        [offset + 4, 30, 30, {"click": [1, 26, 0]}],
        [offset + 5, 45, 15, {"writer": [2, 4, 0]}],
        [offset + 8, 80, 80, {"send": [2, 72, 1]}],
    ]
    return events, clocks


def parse(events, clocks):
    return read_steps(events, clocks, "run")


def test_fixed_cohort_with_fewer_calls_in_candidate():
    events, clocks = sample()
    old = parse(events, clocks)
    clocks[2][3]["send"] = [1, 4, 0]
    new = parse(events, clocks)
    align(old, new)
    assert old[KEY].calls == 2 and new[KEY].calls == 1
    assert old[KEY].context.immediate == ("s1", None)
    assert cohorts(old, {KEY: 6})["repeated / click"] == [KEY]


def test_empty_wrapper_does_not_hide_reload_or_leak_into_next_case():
    events, clocks = sample()
    clocks[1][3]["reload"] = [1, 7, 0]
    second, times = sample("d", "q", 9)
    second = second[:1] + second[5:]
    rows = parse(events + second, clocks + times[2:])
    assert rows[KEY].context.label == "reload"
    assert rows["d", "v", "s3"].context.label == "initial"


@pytest.mark.parametrize(
    "fault",
    ["double click", "reload", "claim", "assertion", "nbsp", "word", "variant", "policy", "target"],
)
def test_changed_context_cannot_join_reference(fault):
    events, clocks = sample()
    old = parse(events, clocks)
    if fault == "double click":
        clocks[0][3]["click"][0] = 2
    elif fault == "reload":
        clocks[1][3]["reload"] = [1, 5, 0]
    elif fault in {"claim", "assertion"}:
        events[6][fault + "_id"] = "other"
    elif fault == "target":
        events[6]["expected"]["target"] = events[6]["actual"]["target"] = "other"
    elif fault in {"nbsp", "word"}:
        events[6]["expected"]["text"] = "Order\u00a0saved" if fault == "nbsp" else "Order failed"
    else:
        for e in events:
            e["variant_id" if fault == "variant" else "policy_digest"] = "other"
    with pytest.raises(AssertionError):
        align(old, parse(events, clocks))


@pytest.mark.parametrize(
    "fault",
    [
        "proof",
        "attempt",
        "worker",
        "run",
        "api",
        "failed",
        "target mismatch",
        "unmatched",
        "diff",
        "partial",
        "missing",
        "duplicate",
        "scope",
        "depth",
        "children",
        "clock",
        "spare",
        "short",
        "budget",
        "count",
        "errors",
        "truncated",
    ],
)
def test_reject_damaged_observation(fault):
    events, clocks = sample()
    check = events[6]
    if fault in {"proof", "attempt", "run", "worker"}:
        check[fault if fault == "worker" else fault + "_id"] = "other"
    elif fault == "api":
        check["oracle_kind"] = "api"
    elif fault == "failed":
        check["outcome"] = "failed"
    elif fault == "target mismatch":
        check["actual"]["target"] = "other"
    elif fault == "unmatched":
        check["actual"]["matched"] = 1
    elif fault == "diff":
        check["diff"] = "mismatch"
    elif fault == "partial":
        check["expected"]["exact"] = False
    elif fault == "missing":
        del events[6]
    elif fault == "duplicate":
        events.insert(7, check.copy())
        for e in events[7:]:
            e["seq"] += 1
        clocks[2][0] += 1
    elif fault == "scope":
        check["step"] = "s2"
    elif fault == "depth":
        events[2]["depth"] = 0
    elif fault == "children":
        events[4]["children"] = 0
    elif fault == "clock":
        clocks[0], clocks[1] = clocks[1], clocks[0]
    elif fault == "spare":
        clocks.append(clocks[-1])
    elif fault == "short":
        clocks.pop()
    elif fault == "budget":
        clocks[2][2] = 30
    elif fault == "count":
        clocks[2][3]["send"][0] = True
    elif fault == "errors":
        clocks[2][3]["send"][2] = 2
    else:
        events.pop()
    with pytest.raises(AssertionError):
        parse(events, clocks)
