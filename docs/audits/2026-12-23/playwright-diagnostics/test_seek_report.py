"""Receipt controls, fabricated clocks only. No timing claims."""

import pytest
from seek_report import partition, schedule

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
    )
    assert sum(part[k] for k in ("setup", "checks", "resolution", "gap")) == part["seek"]


@pytest.mark.parametrize("lag", [0, 10, 37, 50, 55, 90])
def test_no_gap_claim_when_bounds_touch_an_observation(lag):
    assert partition(*example(), lag)["next_floor"] is None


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
