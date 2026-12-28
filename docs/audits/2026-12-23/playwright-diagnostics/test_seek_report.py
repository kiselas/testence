"""Receipt controls, fabricated clocks only. No timing claims."""

import pytest
from seek_report import late_duplicate, marker, partition, schedule

MS = 1_000_000


def lookup(left, right, kind="empty"):
    return [dict(start=left * MS, end=right * MS, exact=True, kind=kind)]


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
            dict(
                start=2 * MS,
                pre=3 * MS,
                checked=5 * MS,
                end=8 * MS,
                kind="retry",
                checks=1,
                lookups=lookup(5, 7),
            ),
            dict(
                start=29 * MS,
                pre=30 * MS,
                checked=31 * MS,
                end=76 * MS,
                kind="return",
                checks=1,
                lookups=lookup(32, 34, "handle"),
            ),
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
        empty_lookups=2,
        handle_lookup=2,
        handoff=1,
        callback_rest=4,
        lookup_after_min=2,
        lookup_after_max=2,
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
        1,
        dict(
            start=10 * MS,
            pre=11 * MS,
            checked=12 * MS,
            end=16 * MS,
            kind="retry",
            checks=1,
            lookups=lookup(13, 15),
        ),
    )
    part = partition(row, driver, 46)
    assert part["next_floor"] is None
    assert (part["gap_after_min"], part["gap_after_max"]) == (9, 13)
    assert part["gap"] == 15
    assert part["empty_lookups"] == 4
    assert (part["lookup_after_min"], part["lookup_after_max"]) == (2, 4)


@pytest.mark.parametrize(
    ("lag", "bounds"),
    [(0, (0, 0)), (25, (0, 1)), (33, (1, 2)), (52, (2, 3)), (53, (2, 4)), (90, (4, 4))],
)
def test_lookup_time_includes_only_overlap_with_browser_marker(lag, bounds):
    part = partition(*example(), lag)
    assert (part["lookup_after_min"], part["lookup_after_max"]) == bounds
    assert (
        sum(part[k] for k in ("empty_lookups", "handle_lookup", "handoff", "callback_rest"))
        == part["resolution"]
    )


def test_link_found_on_first_lookup_has_no_miss_or_gap_cost():
    row, driver = example()
    row["polls"].pop(0)
    part = partition(row, driver, 46)
    assert part["polls"] == 1
    assert part["empty_lookups"] == part["gap"] == part["requested"] == 0
    assert part["handle_lookup"] == 2


@pytest.mark.parametrize(
    ("index", "change"),
    [
        (0, dict(exact=1)),
        (1, dict(exact=False)),
        (0, dict(start=True)),
        (0, dict(start=4 * MS)),
        (0, dict(end=4 * MS)),
        (0, dict(end=9 * MS)),
        (1, dict(start=30 * MS)),
        (1, dict(end=36 * MS)),
        (1, dict(end=34.0 * MS)),
        (0, dict(kind="handle")),
        (0, dict(kind="error")),
        (1, dict(kind="empty")),
        (1, dict(kind="unknown")),
        (0, dict(selector="discard")),
    ],
)
def test_untrusted_or_out_of_order_selector_receipt(index, change):
    row, driver = example()
    row["polls"][index]["lookups"][0].update(change)
    with pytest.raises(AssertionError):
        partition(row, driver, 46)


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("count", [0, 2])
def test_every_poll_has_exactly_one_lookup(index, count):
    row, driver = example()
    row["polls"][index]["lookups"] *= count
    with pytest.raises(AssertionError):
        partition(row, driver, 46)


@pytest.mark.parametrize("fault", ["pointer", "early", "miss", "no_retry", "accepted", "late"])
def test_late_ambiguity_must_interrupt_the_strict_lookup_before_the_pointer(fault):
    row, _ = example()
    row["ok"] = False
    del row["attempt"]
    first, last = row["polls"]
    last["kind"] = last["lookups"][0]["kind"] = "error"
    late_duplicate(row)
    if fault == "pointer":
        row["attempt"] = 35 * MS
    elif fault == "early":
        first["lookups"][0]["kind"] = "handle"
    elif fault == "miss":
        last["lookups"][0]["kind"] = "empty"
    elif fault == "no_retry":
        row["polls"].pop(0)
    elif fault == "accepted":
        row["ok"] = True
    else:
        last["lookups"][0]["end"] = 77 * MS
    with pytest.raises(AssertionError):
        late_duplicate(row)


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
