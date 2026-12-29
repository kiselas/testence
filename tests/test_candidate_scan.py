"""Fresh scans, bounded candidate sets and repeated labels in failure triage."""

from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from testence import kernels, pytest_plugin
from testence.engine import Target
from testence.engine._fingerprint import CandidateScanFailure
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.kernels import reference
from testence.triage.heal import propose

KNOWN = {"role": "heading", "tag": "h4", "text": "Orders", "id": "orders", "classes": ["panel"]}
OLD = Target("css", "#previous")
HEADING = Target("role", "heading", name="Orders")
ROLE = {"kind": "role", "value": "heading", "name": "Orders"}
ROW = {"target": ROLE, "fingerprint": KNOWN}


@pytest.mark.parametrize("label", ["Archive", "X", "Ж" * 80, "🍲", "", "Orders"])
def test_shared_label_never_reuses_a_score_or_a_baseline(monkeypatch, label):
    rows = [
        dict(KNOWN, text=label),
        dict(KNOWN, text=label, role="button", classes=["other"]),
        dict(KNOWN, text=label, testid="current", tag="h6"),
        dict(KNOWN, text=label, id=None, classes=[]),
    ]
    baseline = dict(KNOWN, testid="current")
    expected = [reference.score_candidates(baseline, [row])[0] for row in rows]
    other = dict(baseline, text="Different")
    fresh = [reference.score_candidates(other, [row])[0] for row in rows]
    matcher = Mock(wraps=reference._text_similarity)
    monkeypatch.setattr(reference, "_text_similarity", matcher)
    assert reference.score_candidates(baseline, rows) == expected
    assert reference.score_candidates(other, rows) == fresh
    assert matcher.call_args_list == [call("Orders", label), call("Different", label)]
    assert expected[2] == 1 and len(set(expected)) > 1


@pytest.mark.parametrize("width", [80, 81])
def test_long_labels_are_scored_without_retaining_them(monkeypatch, width):
    row = dict(KNOWN, text="x" * width)
    (score,) = reference.score_candidates(KNOWN, [row])
    compare = Mock(wraps=reference._text_similarity)
    monkeypatch.setattr(reference, "_text_similarity", compare)
    assert reference.score_candidates(KNOWN, [row] * 4) == [score] * 4
    assert compare.call_count == (1 if width == 80 else 4)


def test_capacity_does_not_change_scores_or_drop_late_candidates(monkeypatch):
    rows = [dict(KNOWN, text=str(i)) for i in range(257)]
    rows.extend([rows[0], rows[-1]])
    expected = [reference.score_candidates(KNOWN, [row])[0] for row in rows]
    compare = Mock(wraps=reference._text_similarity)
    monkeypatch.setattr(reference, "_text_similarity", compare)
    assert reference.score_candidates(KNOWN, rows) == expected
    assert compare.call_count == 258


@pytest.mark.parametrize("count", [0, 2, 5])
def test_repeated_addresses_keep_ambiguity_and_a_fresh_next_scan(count):
    engine = Mock()
    engine.candidate_elements.return_value = [dict(ROW, target=dict(ROLE)) for _ in range(5)]
    engine.count.side_effect = [count, 1]
    proposal = propose(engine, "review", OLD, KNOWN)
    assert proposal is not None
    assert proposal.ambiguous and proposal.runner_up == proposal.score == 1
    assert len(proposal.considered) == 5 and f"matches {count} elements" in proposal.rationale
    engine.count.assert_called_once_with(HEADING)
    again = propose(engine, "review", OLD, KNOWN)
    assert again is not None
    assert again.ambiguous and "matches " not in again.rationale
    assert engine.count.call_count == engine.candidate_elements.call_count == 2


def test_unique_alternative_still_checked_once_within_top_five():
    engine = Mock()
    other = dict(ROLE, name="Yesterday")
    unique = dict(ROLE, name="Today")
    addresses = [ROLE, ROLE, other, other, unique]
    engine.candidate_elements.return_value = [dict(ROW, target=dict(a)) for a in addresses]
    engine.count.side_effect = [2, 2, 1]
    proposal = propose(engine, "review", OLD, KNOWN)
    assert proposal is not None
    assert proposal.new_target == unique and proposal.ambiguous
    assert engine.count.call_args_list == [
        call(HEADING),
        call(Target("role", "heading", name="Yesterday")),
        call(Target("role", "heading", name="Today")),
    ]
    assert [r["target"] for r in proposal.considered] == addresses


@pytest.mark.parametrize(
    "bad", [None, {}, [ROW, {"target": ROLE}], [ROW] * 2001, RuntimeError("interrupted")]
)
def test_unavailable_candidates_cannot_be_reported_as_product_deletion(bad):
    engine = PlaywrightCdpEngine()
    engine._page = Mock()
    engine._page.evaluate.side_effect = [bad, bad]
    rows = engine.candidate_elements()
    assert rows == [] and isinstance(rows, CandidateScanFailure)
    assert propose(engine, "review", OLD, KNOWN) is None
    assert engine._page.evaluate.call_count == 2


def test_adapter_failure_preserves_original_failure():
    engine = Mock()
    engine.candidate_elements.side_effect = RuntimeError("unavailable")
    assert propose(engine, "review", OLD, KNOWN) is None
    engine.count.assert_not_called()


@pytest.mark.parametrize("result", [RuntimeError("private"), True, 1.1, "1", -1, None])
def test_unconfirmed_match_is_ambiguous(result):
    engine = Mock()
    engine.candidate_elements.return_value = [ROW]
    engine.count.side_effect = [result]
    suggestion = propose(engine, "review", OLD, KNOWN)
    assert suggestion is not None
    assert suggestion.ambiguous and "uniqueness could not be verified" in suggestion.rationale
    assert "private" not in suggestion.rationale
    engine.count.assert_called_once_with(HEADING)


def test_engine_without_count_keeps_an_explicitly_unconfirmed_hint():
    engine = Mock(spec_set=["candidate_elements"])
    engine.candidate_elements.return_value = [ROW]
    suggestion = propose(engine, "review", OLD, KNOWN)
    assert suggestion is not None
    assert suggestion.ambiguous and suggestion.new_target == ROLE


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"fingerprint": KNOWN},
        {"target": ROLE},
        dict(ROW, target=None),
        dict(ROW, target={"kind": "mystery", "value": "x"}),
        dict(ROW, target=dict(ROLE, value="")),
        dict(ROW, target=dict(ROLE, name=1)),
    ],
)
def test_malformed_adapter_row_invalidates_the_entire_set(bad):
    engine = Mock()
    engine.candidate_elements.return_value = [ROW, bad]
    report: dict[str, object] = {}
    assert propose(engine, "review", OLD, KNOWN, diagnostics=report) is None
    assert report == {"candidate_scan": "invalid"}
    engine.count.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [[float("nan")], [float("inf")], [True], [1.01], [-1], [], [1, 1], RuntimeError("private")],
)
def test_invalid_scores_cannot_win_or_imply_deletion(monkeypatch, response):
    engine = Mock()
    engine.candidate_elements.return_value = [ROW]
    report: dict[str, object] = {}
    monkeypatch.setattr(kernels, "score_candidates", Mock(side_effect=[response]))
    assert propose(engine, "review", OLD, KNOWN, diagnostics=report) is None
    assert report == {
        "candidate_scan": "complete",
        "candidate_count": 1,
        "candidate_ranking": "error" if isinstance(response, RuntimeError) else "invalid",
    }
    engine.count.assert_not_called()


def test_summary_reset_and_equivalent_css_targets():
    engine = Mock()
    address = {"kind": "css", "value": "#new"}
    engine.candidate_elements.side_effect = [
        [dict(ROW, target=address), dict(ROW, target=dict(address, name=None))],
        CandidateScanFailure("limit"),
    ]
    engine.count.return_value = 2
    report: dict[str, object] = {"unchanged": True}
    proposal = propose(engine, "review", OLD, KNOWN, diagnostics=report)
    assert proposal is not None
    assert proposal.ambiguous and report["candidate_count"] == 2
    engine.count.assert_called_once_with(Target("css", "#new"))
    assert propose(engine, "review", OLD, KNOWN, diagnostics=report) is None
    assert report == {"unchanged": True, "candidate_scan": "limit"}
    assert propose(engine, "review", OLD, None, diagnostics=report) is None
    assert report == {"unchanged": True}


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ("limit", "limit"),
        (RuntimeError("private message"), "error"),
        ({"text": "private body"}, "invalid"),
        ([], "complete"),
    ],
)
def test_pack_marks_unavailable_scan_without_publishing_a_false_verdict(
    tmp_path, monkeypatch, data, reason
):
    engine = PlaywrightCdpEngine()
    engine._page = Mock()
    engine._page.evaluate.side_effect = [data]
    state: dict[str, bool] = {}
    monkeypatch.setattr(engine, "_testence_state", state, raising=False)
    failure = SimpleNamespace(target=OLD, intent="review")
    store = Mock()
    store.get.return_value = KNOWN
    item = Mock(
        spec=pytest.Item,
        stash={
            pytest_plugin._ENGINE_KEY: engine,
            pytest_plugin._ACTIONS_KEY: SimpleNamespace(last_failure=failure),
            pytest_plugin._FINGERPRINTS_KEY: store,
        },
    )
    writer = Mock(run_dir=tmp_path)
    pack = Mock(return_value=tmp_path / "evidence")
    monkeypatch.setattr(pytest_plugin, "assemble_pack", pack)
    lifecycle = Mock(spec=pytest_plugin._LifecycleState, writer=writer)
    assert pytest_plugin._failure_pack(item, lifecycle, "case", "original") == "evidence"
    receipt = item.stash[pytest_plugin._CAPTURE_KEY]
    assert receipt["status"] == "saved" and receipt["candidate_scan"] == reason
    assert "private" not in repr(receipt)
    assert state["any_failed"]
    assert pack.call_args.kwargs["error"] == "original"
    if reason == "complete":
        assert (
            receipt["candidate_count"] == 0
            and pack.call_args.kwargs["heal"].verdict_hint == "real_bug"
        )
    else:
        assert "candidate_count" not in receipt and pack.call_args.kwargs["heal"] is None


def test_successful_empty_scan_retains_deletion_hint():
    engine = PlaywrightCdpEngine()
    engine._page = Mock()
    engine._page.evaluate.return_value = []
    proposal = propose(engine, "review", OLD, KNOWN)
    assert proposal is not None
    assert proposal.verdict_hint == "real_bug" and proposal.new_target is None


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5, 6])
def test_heading_fingerprint_matches_resolvable_candidate(browser, level):
    page = browser._require_page()
    page.set_content(f'<h{level} id="orders">Orders</h{level}>')
    target = Target("role", "heading", name="Orders")
    browser.expect_count(target, 1)
    original = browser.element_fingerprint(target)
    assert original["role"] == "heading" and original["tag"] == f"h{level}"
    assert original["id"] == "orders"
    assert browser.candidate_elements() == [{"fingerprint": original, "target": ROLE}]


@pytest.mark.parametrize("level", [4, 5, 6])
def test_explicit_role_precedes_the_heading_tag(browser, level):
    browser._require_page().set_content(
        f'<h{level} role="button" aria-label="Orders">Panel</h{level}>'
    )
    (candidate,) = browser.candidate_elements()
    target = Target(**candidate["target"])
    assert target == Target("role", "button", name="Orders")
    browser.expect_count(target, 1)
    assert browser.element_fingerprint(target) == candidate["fingerprint"]
    assert candidate["fingerprint"]["role"] == "button"


def test_identical_names_on_different_levels_are_ambiguous(browser):
    browser._require_page().set_content(
        "<h2>Orders</h2><h4>Orders</h4><h5 hidden>Orders</h5><h6>Orders</h6>"
    )
    rows = browser.candidate_elements()
    assert [r["fingerprint"]["tag"] for r in rows] == ["h2", "h4", "h6"]
    proposal = propose(browser, "review", OLD, rows[1]["fingerprint"])
    assert proposal is not None
    assert proposal.ambiguous and "matches 3 elements" in proposal.rationale
    browser.expect_count(HEADING, 3)
    browser.expect_count(OLD, 0)


def test_unlabelled_control_id_is_a_literal_css_address(browser):
    browser._require_page().set_content('<input type="password" id="secret:field">')
    (candidate,) = browser.candidate_elements()
    assert candidate["target"] == {"kind": "css", "value": r"#secret\:field", "name": None}
    assert browser.element_fingerprint(Target(**candidate["target"]))["id"] == "secret:field"


@pytest.mark.parametrize("count", [1999, 2000, 2001])
def test_cutoff_cannot_hide_a_late_twin(browser, count):
    page = browser._require_page()
    page.set_content(
        "<h4 hidden>Orders</h4>" * 20 + "<h4>Orders</h4>" + "<button>Item</button>" * 1999
    )
    if count == 1999:
        page.locator("button").last.evaluate("el => el.remove()")
    if count == 2001:
        page.evaluate("document.body.insertAdjacentHTML('beforeend','<h6>Orders</h6>')")
    rows = browser.candidate_elements()
    if count == 2001:
        assert isinstance(rows, CandidateScanFailure)
        assert rows.reason == "limit"
        assert rows == []
        assert propose(browser, "review", OLD, KNOWN) is None
        browser.expect_count(HEADING, 2)
    else:
        assert len(rows) == count and rows[0]["target"] == ROLE
