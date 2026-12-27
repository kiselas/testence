"""An author's screen inventory must not borrow a neighbour's navigation or recovery."""

from pathlib import Path

import pytest

from testence import inventory

_CASE = dict(
    test="checkout",
    project_id="shop",
    case_id="pay",
    worker="gw0",
    variant_id="mobile",
    attempt_id="a1",
    proof_id="one",
)


def _event(kind, **fields):
    return {**_CASE, "kind": kind, **fields}


def _step(page="/pay", target="role='button' name='Buy'", **scope):
    return [
        _event("step.start", step="s1", page_url=page, target=target, intent="buy", **scope),
        _event("step.end", step="s1", status="fail", **scope),
    ]


@pytest.mark.parametrize(
    "field", ["test", "project_id", "case_id", "variant_id", "worker", "attempt_id", "proof_id"]
)
def test_interleaved_step_ids_and_api_sources_are_local_to_a_visit(field):
    other = {field: "different"}
    first, last = _step()
    start, end = _step("/menu", "role='link'", **other)
    pages = inventory.collect(
        [
            first,
            start,
            last,
            end,
            _event("net", reads=[{"path": "/orders"}]),
            _event("api.request", url="/items", **other),
            _event("test.end", status="failed"),
            _event("test.end", status="passed", **other),
        ],
        Path("."),
    )
    assert set(pages["/pay"]["targets"]) == {"role='button' name='Buy'"}
    assert set(pages["/menu"]["targets"]) == {"role='link'"}
    assert set(pages["/pay"]["api"]) == {"GET /orders"}
    assert set(pages["/menu"]["api"]) == {"test GET /items"}
    assert not next(iter(pages["/pay"]["traps"].values()))["then_green"]
    assert next(iter(pages["/menu"]["traps"].values()))["then_green"]


@pytest.mark.parametrize("changed", ["test", "project_id", "case_id", "variant_id", "worker", None])
def test_explicit_retry_must_finish_in_the_same_chain(changed):
    other = {changed: "other"} if changed else {}
    pages = inventory.collect(
        [
            *_step(),
            _event("test.end", status="failed", rerun=True),
            _event("test.end", status="passed", attempt_id="a2", proof_id="two", **other),
        ],
        Path("."),
    )
    [trap] = pages["/pay"]["traps"].values()
    assert trap["then_green"] is (changed is None)
    assert trap["errors"] == []


def test_normal_pass_and_different_variant_cannot_recover_a_failure():
    pages = inventory.collect(
        [
            *_step(),
            _event("test.end", status="failed"),
            _event("test.end", status="passed", attempt_id="a2", proof_id="two"),
            *_step(variant_id="desktop"),
            _event("test.end", status="passed", variant_id="desktop"),
        ],
        Path("."),
    )
    page = pages["/pay"]
    assert {t["variant_id"]: t["then_green"] for t in page["traps"].values()} == {
        "mobile": False,
        "desktop": True,
    }
    text = inventory.render(page, [])
    assert "mobile" in text and "desktop" in text
    assert "not green yet" in text and "then green" in text


def test_failure_before_navigation_does_not_move_to_a_later_page():
    pages = inventory.collect(
        [*_step(None), *_step(), _event("test.end", status="failed")], Path(".")
    )
    assert len(pages[inventory.UNKNOWN_PAGE]["traps"]) == 1
    assert len(pages["/pay"]["traps"]) == 1


def test_delimiters_in_test_names_and_attempt_ids_cannot_merge_pages():
    first, last = _step(test="a#b", attempt_id="c")
    start, end = _step("/menu", "role='link'", test="a", attempt_id="b#c")
    pages = inventory.collect([first, start, last, end], Path("."))
    assert set(pages["/pay"]["targets"]) == {"role='button' name='Buy'"}
    assert set(pages["/menu"]["targets"]) == {"role='link'"}


def test_repeated_target_is_parsed_once_and_only_observed_green_text_is_listed(monkeypatch):
    calls = []
    original = inventory._target_parts

    def counted(target):
        calls.append(target)
        return original(target)

    monkeypatch.setattr(inventory, "_target_parts", counted)
    events = []
    for status, text in [("ok", "First"), ("fail", "Wrong"), ("ok", "Second"), ("ok", "")]:
        start, end = _step(target="role='status'")
        op = {"method": "expect_text", "producer": "testence.dsl.steps.Actions.expect_text"}
        start.update(operation=dict(op, dispatch="not_called"), intent="expect 'Hidden' at status")
        end.update(
            status=status, fingerprint={"text": text}, operation=dict(op, dispatch="returned")
        )
        events.extend([start, end])
    page = inventory.collect(events, Path("."))["/pay"]
    assert page["expect_text_samples"] == ["First", "Second"]
    assert page["texts"] == []
    assert calls == ["role='status'"]


@pytest.mark.parametrize("damage", ["missing", "producer", "dispatch", "different"])
def test_unconfirmed_text_dispatch_supplies_no_check_sample(damage):
    start, end = _step()
    op = {"method": "expect_text", "producer": "testence.dsl.steps.Actions.expect_text"}
    if damage == "producer":
        op["producer"] = "custom"
    start.update(operation=dict(op, dispatch="not_called"))
    end.update(status="ok", fingerprint={"text": "unconfirmed"})
    if damage != "missing":
        end.update(operation=dict(op, dispatch="raised" if damage == "dispatch" else "returned"))
    if damage == "different":
        end["operation"]["engine_type"] = "different"
    assert inventory.collect([start, end], Path("."))["/pay"]["expect_text_samples"] == []


def test_new_samples_cannot_displace_existing_manual_or_legacy_text():
    older = inventory._empty_page("/pay")
    del older["expect_text_samples"]
    older["texts"] = [str(i) for i in range(50)]
    new = inventory._empty_page("/pay")
    new["expect_text_samples"] = ["Saved"]
    result = inventory._merge(older, new)
    assert result["texts"] == older["texts"]
    assert result["expect_text_samples"] == ["Saved"]
    text = inventory.render(result, ["## Notes <!-- manual -->\n\nSave this.\n"])
    assert "- Saved" in text and "- 49" in text and "Save this." in text
