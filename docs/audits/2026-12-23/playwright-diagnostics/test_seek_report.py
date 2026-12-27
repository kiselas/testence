"""Receipt controls, fabricated clocks only. No timing claims."""

import pytest
from seek_report import marker, partition, schedule

MS = 1_000_000


def example() -> tuple[dict, dict]:
    row = dict(
        id=14,
        eligible=True,
        ok=True,
        native=[20, 50, 100, 100, 500],
        used=[20, 50, 100, 100, 500],
        loops=1,
        budget=4000,
        timeout=4000,
        begin=1 * MS,
        attempt=35 * MS,
        end=80 * MS,
        cpuUs=1300,
        polls=[
            dict(start=2 * MS, pre=3 * MS, checked=5 * MS, end=8 * MS, kind="retry", checks=1),
            dict(start=29 * MS, pre=30 * MS, checked=31 * MS, end=76 * MS, kind="return", checks=1),
        ],
    )
    driver = dict(
        id=14,
        safe=True,
        events=[
            ["begin", MS],
            ["attempt", 35 * MS],
            ["check", 36 * MS],
            ["ready", 58 * MS],
            ["input", 60 * MS],
            ["done", 64 * MS],
            ["settled", 71 * MS],
            ["end", 80 * MS],
        ],
    )
    return row, driver


def test_partition_ends_at_first_attempt():
    row, driver = example()
    schedule(row, "native")
    part = partition(row, driver, 46)
    assert part == dict(
        seek=34,
        setup=1,
        checks=3,
        resolution=9,
        cpu=1.3,
        gap=21,
        requested=20,
        polls=2,
        lag=46,
        next_floor=9,
        after_marker_min=15,
        after_marker_max=23,
        gap_after_min=9,
        gap_after_max=17,
        retry_after_min=0,
        retry_after_max=0,
    )
    assert sum(part[k] for k in ("setup", "checks", "resolution", "gap")) == part["seek"]


@pytest.mark.parametrize("lag", [0, 10, 37, 50, 55, 90])
def test_no_gap_claim_when_bounds_touch_an_observation(lag):
    assert partition(*example(), lag)["next_floor"] is None


@pytest.mark.parametrize(
    ("lag", "search", "gaps"),
    [
        (0, (0, 0), (0, 0)),
        (26, (0, 3), (0, 0)),
        (37, (6, 14), (0, 8)),
        (55, (24, 32), (18, 21)),
        (90, (34, 34), (21, 21)),
    ],
)
def test_clip_partial_overlap_to_the_search_and_the_actual_gap(lag, search, gaps):
    part = partition(*example(), lag)
    assert (part["after_marker_min"], part["after_marker_max"]) == search
    assert (part["gap_after_min"], part["gap_after_max"]) == gaps


def test_add_only_disjoint_pauses_after_the_marker():
    row, driver = example()
    row["polls"].insert(
        1, dict(start=10 * MS, pre=11 * MS, checked=12 * MS, end=16 * MS, kind="retry", checks=1)
    )
    part = partition(row, driver, 46)
    assert part["next_floor"] is None
    assert (part["gap_after_min"], part["gap_after_max"]) == (9, 13)
    assert part["gap"] == 15


def test_interval_is_independent_of_driver_origin_and_rounds_outwards():
    _, driver = example()
    shift = 2**53 - 100 * MS
    for event in driver["events"]:
        event[1] += shift
    result = marker(driver, 46.0000005)
    assert result.earliest == shift + 12 * MS - 1
    assert result.latest == shift + 20 * MS
    assert result.overlap(result.begin, result.attempt) == (15 * MS, 23 * MS + 1)


@pytest.mark.parametrize(("lag", "retry"), [(0, (0, 0)), (18, (2, 8)), (46, (10, 10))])
def test_release_inside_pointer_retries_is_separate_from_search(lag, retry):
    row, driver = example()
    driver["events"][3:3] = [
        ["disabled", 37 * MS],
        ["retry", 38 * MS],
        ["check", 41 * MS],
        ["disabled", 42 * MS],
        ["retry", 43 * MS],
        ["check", 50 * MS],
    ]
    part = partition(row, driver, lag)
    assert (part["retry_after_min"], part["retry_after_max"]) == retry
    if lag == 18:
        assert part["after_marker_max"] == part["gap_after_max"] == 0


@pytest.mark.parametrize("index", range(8))
def test_reject_float_aliases_of_every_driver_mark(index):
    row, driver = example()
    driver["events"][index][1] = float(driver["events"][index][1])
    with pytest.raises(AssertionError):
        partition(row, driver, 46)


@pytest.mark.parametrize("index", [2, 3, 6])
def test_missing_intermediate_mark_does_not_establish_a_click(index):
    _, driver = example()
    driver["events"].pop(index)
    with pytest.raises(AssertionError):
        marker(driver, 46)


@pytest.mark.parametrize("lag", [True, -1, None, float("inf"), float("nan"), 30000])
def test_unusable_renderer_lag(lag):
    with pytest.raises(AssertionError):
        partition(*example(), lag)


@pytest.mark.parametrize("budget", [500, 700, 2499, 2500, 4000])
def test_dense_adds_checks_with_same_tail_interval(budget):
    row, _ = example()
    row["budget"] = budget
    row["timeout"] = budget
    row["native"] = [20, 50, 100, 100] + ([500] if budget >= 2500 else [])
    row["used"] = [20, 50, 50, 50, 100] + ([100] * 5 + [500] if budget >= 2500 else [])
    schedule(row, "denser")
    assert row["native"][-1] == row["used"][-1]
    with pytest.raises(AssertionError):
        schedule(row, "native")


@pytest.mark.parametrize(
    "bad",
    [
        dict(loops=2),
        dict(loops=True),
        dict(budget=True),
        dict(budget=0),
        dict(timeout=3900),
        dict(eligible=False),
        dict(eligible=1),
        dict(native=[20]),
        dict(used=[]),
        dict(used=[20, 50, 100, 100]),
        dict(budget=2499),
    ],
)
def test_wrong_driver_schedule_is_never_scored(bad):
    row, _ = example()
    row.update(bad)
    with pytest.raises(AssertionError):
        schedule(row, "native")


@pytest.mark.parametrize(
    "change",
    [
        dict(checks=True),
        dict(checks=0),
        dict(checks=2),
        dict(start=0),
        dict(start=9 * MS),
        dict(pre=MS),
        dict(checked=0),
        dict(checked=9 * MS),
        dict(checked=True),
        dict(end=30 * MS),
        dict(kind="return"),
        dict(kind="error"),
    ],
)
def test_incomplete_or_overlapping_poll_does_not_count(change):
    row, driver = example()
    row["polls"][0].update(change)
    with pytest.raises(AssertionError):
        partition(row, driver, 46)


@pytest.mark.parametrize(
    "fault",
    [
        "id",
        "force",
        "late",
        "missing",
        "wrong",
        "earlier",
        "duplicate",
        "input",
        "end",
        "result",
        "cpu",
        "attempt",
    ],
)
def test_driver_and_callback_receipts_must_agree(fault):
    row, driver = example()
    if fault == "id":
        row["id"] += 1
    elif fault == "force":
        driver["safe"] = False
    elif fault == "late":
        row["polls"][-1]["end"] += 10 * MS
    elif fault == "missing":
        row["polls"].clear()
    elif fault == "wrong":
        row["polls"][-1]["kind"] = "retry"
    elif fault == "earlier":
        row["polls"][-1]["end"] = 34 * MS
    elif fault == "duplicate":
        driver["events"].insert(1, ["attempt", 10 * MS])
    elif fault == "input":
        driver["events"].insert(5, ["input", 61 * MS])
    elif fault == "end":
        row["end"] += 1
    elif fault == "result":
        row["ok"] = 1
    elif fault == "cpu":
        row["cpuUs"] = -1
    else:
        row["attempt"] += 1
    with pytest.raises((AssertionError, ValueError)):
        partition(row, driver, 46)
