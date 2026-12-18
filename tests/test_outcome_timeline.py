"""Known clocks and known stalls, independent of browser timing noise."""

import pytest

from bench.outcome_timeline import analyze, check_controls, offset, windows


def variant(number=0, steps=1, *, controls=False):
    # Each bracket permits a common host minus page offset of 998..1002 ms.
    def bracket(t):
        return [t - 1, t - 1000, t + 1]

    page = dict(
        number=number,
        worker=f"gw{number}",
        clocks=[bracket(t) for t in (1010, 1030, 1050, 20100, 20200, 20300)],
        host=[],
        browser=[],
    )
    posts = []
    for i in range(1, steps + 1):
        t = i * 3000
        slow = controls and ((number < 3 and i == 2) or (number == 0 and i == 3))
        sending = t + 30 + (700 if slow else 0)
        end = sending + 560 + (600 if controls and number == 0 and i == 4 else 0)
        page["host"].append([i, t - 25, t, t + 40, end + 50])
        page["browser"].append(
            dict(
                revision=i,
                delay=550,
                dispatch=t + 10 - 1000,
                received=sending + 10 - 1000,
                dom=end - 1000,
                frame=end + 12 - 1000,
            )
        )
        posts.append(
            dict(
                number=number,
                revision=i,
                entered=t + 20,
                synced=t + 21,
                released=sending - 9,
                acquired=sending - 8,
                sending=sending,
                sent=sending + 5,
            )
        )
    return page, posts


def one(page, posts):
    return analyze([page], posts, {0: "gw0"}, len(page["host"]), (550,))


def test_intervals_keep_the_clock_error_and_exclude_application_time():
    page, posts = variant()
    result = one(page, posts)
    (row,) = result["rows"]
    assert row["before_ms"] == 25 and row["click_ms"] == 40
    assert row["handler_ms"] == 10 and row["lock_ms"] == 1 and row["send_ms"] == 5
    assert row["ingress_ms"] == [8, 12] and row["response_ms"] == [8, 12]
    assert row["ui_ms"] == 550 and row["ui_extra_ms"] == 0 and row["frame_ms"] == 12
    assert row["detection_ms"] == [48, 52] and row["uncertainty_ms"] == 4
    assert result["stalls"] == [] and len(result["expected"]) == 1
    assert result["summary"]["frame_ms"]["n"] == 1


def test_result_before_click_returns_only_charges_remaining_wait():
    page, posts = variant()
    page["host"][0][3] = 3620
    assert one(page, posts)["rows"][0]["detection_ms"] == [20, 20]


def test_missing_frame_is_an_explicit_gap_not_zero_time():
    page, posts = variant()
    del page["browser"][0]["frame"]
    result = one(page, posts)
    assert result["missing_frames"] == 1
    assert "frame_ms" not in result["summary"]


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "worker",
        "number",
        "order",
        "extra",
        "duplicate",
        "delay",
        "reverse",
        "offset",
        "nan",
        "truncated",
    ],
)
def test_missing_or_inconsistent_evidence_cannot_produce_a_breakdown(bad):
    page, posts = variant(steps=2)
    if bad == "missing":
        posts.pop()
    elif bad == "worker":
        page["worker"] = "gw7"
    elif bad == "number":
        page["number"] = 3
    elif bad == "order":
        page["browser"].reverse()
    elif bad == "extra":
        posts.append(dict(posts[0], number=7))
    elif bad == "duplicate":
        posts.append(posts[0])
    elif bad == "delay":
        page["browser"][0]["delay"] = 0
    elif bad == "reverse":
        posts[0]["sent"] = 0
    elif bad == "offset":
        page["browser"][0]["dom"] += 100
    elif bad == "nan":
        page["browser"][1]["dispatch"] = float("nan")
    elif bad == "truncated":
        page["host"].pop()
    with pytest.raises(ValueError):
        one(page, posts)


def test_missing_or_drifting_clock_probes_are_rejected():
    clocks = variant()[0]["clocks"]
    with pytest.raises(ValueError, match="missing"):
        offset(clocks[:-1])
    clocks[-1][1] += 40
    with pytest.raises(ValueError, match="inconsistent"):
        offset(clocks)


def test_each_revision_must_agree_on_the_same_page_clock():
    page, posts = variant(steps=2)
    page["browser"][0]["dispatch"] = 1999  # offset >= 1001
    page["browser"][1]["dispatch"] = 5021  # offset <= 999
    with pytest.raises(ValueError, match="inconsistent cross-clock timestamps"):
        one(page, posts)


def test_clock_constraints_apply_to_earlier_revisions_as_well():
    page, posts = variant(steps=2)
    page["browser"][1]["dispatch"] = 4999
    result = one(page, posts)
    assert [r["uncertainty_ms"] for r in result["rows"]] == [1, 1]
    assert result["rows"][0]["to_dispatch_ms"] == [11, 12]
    assert result["rows"][0]["return_ms"] == [28, 29]


def test_server_alignment_is_not_reported_as_an_unexpected_stall():
    page, posts = variant()
    for k in ("synced", "released", "acquired", "sending", "sent"):
        posts[0][k] += 600
    for k in ("received", "dom", "frame"):
        page["browser"][0][k] += 600
    page["host"][0][-1] += 600
    result = one(page, posts)
    assert result["rows"][0]["sync_ms"] == 601
    assert not result["stalls"]


def test_shared_windows_use_distinct_workers_and_half_open_boundaries():
    def span(worker, start, end):
        return dict(worker=worker, start=start, end=end)

    rows = [span(0, 0, 550), span(0, 0, 500), span(1, 550, 1100), span(2, 200, 600)]
    assert windows(rows[:3]) == []
    assert [(w["ms"], w["workers"]) for w in windows(rows)] == [(300, 2), (50, 2), (50, 2)]
    assert windows([span(0, 0, 800), span(1, 0, 399)]) == []


def controls():
    variants = [variant(n, 4, controls=True) for n in range(4)]
    return analyze(
        [p for p, _ in variants],
        [s for _, posts in variants for s in posts],
        {i: f"gw{i}" for i in range(4)},
        4,
        (550,),
    )


def test_timing_controls_distinguish_shared_expected_isolated_and_blocked():
    result = controls()
    check_controls(result)
    assert [(w["ms"], w["workers"]) for w in result["shared_windows"]] == [(709, 3)]
    assert [(s["number"], s["revision"], s["phase"]) for s in result["stalls"]] == [
        (0, 2, "backend"),
        (1, 2, "backend"),
        (2, 2, "backend"),
        (0, 3, "backend"),
        (0, 4, "extra_ui"),
    ]
    assert max(w["workers"] for w in result["expected_windows"]) == 4


@pytest.mark.parametrize("missing", ["expected_windows", "shared_windows"])
def test_failed_injection_cannot_pass_as_a_control(missing):
    result = controls()
    result[missing] = []
    with pytest.raises(ValueError):
        check_controls(result)


def phased():
    page, posts = variant()
    # DOM at 3590 ± 2 ms on the host. The strict scan follows the first signal.
    page["phases"] = [dict(revision=1, calls=2, signals=[3625], scans=[[3626, 3636]])]
    return page, posts


def test_signal_strict_scan_and_tail_cover_the_detection_interval():
    page, posts = phased()
    (row,) = one(page, posts)["rows"]
    assert row["probe_calls"] == 2
    assert row["signal_ms"] == [33, 37]
    assert (row["to_scan_ms"], row["scan_ms"], row["after_scan_ms"]) == (1, 10, 4)
    assert row["detection_ms"] == [x + 15 for x in row["signal_ms"]]
    page["host"][0][3] = 3620
    assert one(page, posts)["rows"][0]["signal_ms"] == [5, 5]


@pytest.mark.parametrize(
    "changes",
    [
        dict(revision=2),
        dict(revision=True),
        dict(calls=0),
        dict(calls=True),
        dict(signals=[]),
        dict(signals=[3570]),
        dict(signals=[3625, 3626]),
        dict(scans=[]),
        dict(scans=[None]),
        dict(scans=[[3624, 3630]]),
        dict(scans=[[3637, 3636]]),
        dict(scans=[[3626, 3641]]),
        dict(scans=[[3626, 3630], [3632, 3636]]),
    ],
)
def test_bad_signal_or_scan_cannot_disappear_in_the_average(changes):
    page, posts = phased()
    page["phases"][0].update(changes)
    with pytest.raises(ValueError):
        one(page, posts)


def test_required_or_partially_recorded_phases_cannot_be_omitted():
    page, posts = variant()
    with pytest.raises(ValueError, match="outcome phases"):
        analyze([page], posts, {0: "gw0"}, 1, (550,), require_phases=True)
    for incomplete in ([], [None], [{}], None):
        page["phases"] = incomplete
        with pytest.raises(ValueError):
            one(page, posts)
