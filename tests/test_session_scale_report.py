"""One fixed order, including the independent read and cleanup."""

import json

import pytest

from bench.session_scale_report import check_totals, checked_events


def order():
    rows = []

    def add(kind, **extra):
        rows.append(
            dict(
                kind=kind,
                worker="gw0",
                test="test_save[0]",
                variant_id="a",
                proof_id="p",
                parameters={"number": "n"},
                **extra,
            )
        )

    def request(method="GET", value=None):
        add(
            "api.request",
            url="/state",
            method=method,
            status=204 if method == "DELETE" else 200,
            response={"body": {"order": value}},
        )

    add("test.start")
    for phase in ("context.fresh", "context.create", "page.create"):
        add("note", lifecycle_phase=phase, ok=True)
    request()
    for i, (intent, method) in enumerate(
        (
            ("open /form", None),
            ("expect 'Pending' at testid='message'", None),
            ("fill role='textbox' name='Order'", "fill"),
            ("click role='button' name='Save'", "click"),
            ("expect 'Saved' at testid='message'", "expect_text"),
        ),
        1,
    ):
        op = (
            dict(
                method=method,
                producer=f"testence.dsl.steps.Actions.{method}",
                engine_type="testence.engine.playwright_cdp.PlaywrightCdpEngine",
            )
            if method
            else None
        )
        add("step.start", intent=intent, step=f"s{i}", weakenings=[], operation=op)
        if i == 5:
            add("assertion", step="s5", oracle_kind="ui")
        add(
            "step.end",
            step=f"s{i}",
            status="ok",
            operation={**op, "dispatch": "returned"} if op else None,
        )
    request(value="order-0")
    add(
        "oracle",
        ok=True,
        oracle_kind="api",
        observation=dict(attempts=1, outcome="passed"),
        actual={"order": "order-0"},
    )
    add("assertion", oracle_kind="api", actual={"order": "order-0"})
    request("DELETE")
    request()
    add("note", lifecycle_phase="context.close", ok=True)
    add("test.end")
    return rows


def inspect(rows, reuse=True, check_form=False):
    ledger = [json.dumps(dict(row, seq=i)) for i, row in enumerate(rows, 1)]
    owner = []
    list(checked_events(ledger, "gw0", {"n": "order-0"}, "/state", reuse, owner, check_form))
    return owner


def test_context_counts_require_corresponding_worker_records():
    rows = order()
    assert inspect(rows) == [0]
    assert inspect([r for r in rows if r.get("lifecycle_phase") != "context.fresh"], False) == [0]
    phases = ("context.create", "page.create", "context.close")
    notes = [dict(kind="note", test="", worker="gw0", lifecycle_phase=p, ok=True) for p in phases]
    assert inspect([*notes[:2], *rows, notes[2]]) == [1]
    with pytest.raises(AssertionError):
        inspect([notes[1], *rows])
    for total, owner in ((12, [0] * 4), (16, [1] * 4)):
        counts = dict.fromkeys(phases, total)
        check_totals(counts, 12, owner)
        with pytest.raises(AssertionError):
            check_totals(counts, 12, [1, 0, 1, 0])
        with pytest.raises(AssertionError):
            check_totals(counts, 12, [1 - owner[0]] * 4)
        counts["context.close"] -= 1
        with pytest.raises(AssertionError):
            check_totals(counts, 12, owner)


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "api",
        "force",
        "fake-engine",
        "not-dispatched",
        "wrong-target",
        "missing-visible",
        "early",
        "repair",
        "other-order",
        "duplicate-poll",
        "different-proof",
        "wrong-worker",
        "cleanup",
        "page",
        "open",
    ],
)
def test_corruptions_rejected_even_when_final_assertions_are_green(fault):
    rows = order()
    start, end = [r for r in rows if r.get("step") == "s4"]
    saved = [r for r in rows if r["kind"] == "api.request"][1]
    oracle = next(r for r in rows if r["kind"] == "oracle")
    if fault == "missing":
        rows.remove(start)
        rows.remove(end)
    elif fault == "api":
        start["operation"]["method"] = end["operation"]["method"] = "post"
    elif fault == "force":
        start["weakenings"] = ["force"]
    elif fault == "fake-engine":
        end["operation"]["engine_type"] = "fake"
    elif fault == "not-dispatched":
        end["operation"]["dispatch"] = "not_called"
    elif fault == "wrong-target":
        start["intent"] = "click role='button' name='Cancel'"
    elif fault == "missing-visible":
        rows.remove(next(r for r in rows if r.get("oracle_kind") == "ui"))
    elif fault == "early":
        rows.remove(saved)
        rows.insert(rows.index(start), saved)
    elif fault == "repair":
        rows.insert(rows.index(saved), dict(saved, method="POST"))
    elif fault == "other-order":
        saved["response"]["body"]["order"] = "order-1"
    elif fault == "duplicate-poll":
        oracle["observation"]["attempts"] = 2
    elif fault == "different-proof":
        oracle["proof_id"] = "q"
    elif fault == "wrong-worker":
        end["worker"] = "gw1"
    elif fault == "cleanup":
        rows[-3]["response"]["body"]["order"] = "order-0"
    elif fault == "page":
        rows.remove(next(r for r in rows if r.get("lifecycle_phase") == "page.create"))
    elif fault == "open":
        rows.pop()
    with pytest.raises(AssertionError):
        inspect(rows)


def test_form_note_must_follow_cleanup_before_context_close():
    rows = order()
    note = {k: rows[0][k] for k in ("worker", "test", "variant_id", "proof_id", "parameters")}
    note.update(kind="note", form_integrity="ok", form_check_us=12)
    complete = rows[:-2] + [note] + rows[-2:]
    assert inspect(complete, check_form=True) == [0]
    with pytest.raises(AssertionError):
        inspect(complete)
    for corrupt in (
        rows,
        rows[:-2] + [note, note] + rows[-2:],
        rows[:-3] + [note] + rows[-3:],
        rows[:-1] + [note] + rows[-1:],
        *(
            rows[:-2] + [dict(note, **change)] + rows[-2:]
            for change in (
                dict(proof_id="other"),
                dict(form_integrity="missing"),
                dict(form_check_us=-1),
                dict(form_check_us=False),
                dict(test=""),
            )
        ),
    ):
        with pytest.raises(AssertionError):
            inspect(corrupt, check_form=True)
