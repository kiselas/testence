"""Receipt integrity checks for the opt-in Playwright text poll observer."""

import pytest
from poll_context import family
from poll_report import join, partition_ms, phases


def receipts():
    host = dict(
        run="example",
        session="a" * 32,
        configured=True,
        errors=[],
        pending=0,
        mode="split",
        rows=[[7, [[15, [1], 120, "timeout"], [85, [3], 90, "ok"]]]],
    )
    common = dict(
        loops=1, late=0, polls=2, strict=True, visible=True, omit=True, backoff=[], cpuUs=1
    )
    driver = dict(
        session=host["session"],
        rows=[
            dict(
                common,
                id=1,
                budget=15,
                abortNs=100,
                elapsedNs=100,
                ok=False,
                spans=[[10, 40, "retry"], [45, 100, "cut"]],
            ),
            dict(
                common,
                id=3,
                budget=85,
                abortNs=None,
                elapsedNs=80,
                ok=True,
                spans=[[5, 15, "retry"], [18, 60, "return"]],
            ),
        ],
    )
    return host, driver


def read(host, driver):
    return join(host, driver, "example", "split", {7: "ok"})[7]


def test_driver_partition_covers_host_once_even_if_timeout_interrupts_the_poll():
    row = read(*receipts())
    assert row["host_ns"] == 210 and row["driver_ns"] == 180
    assert row["setup_ns"] == 15 and row["outside_driver_ns"] == 30
    assert row["gap_ns"] == row["gap_without_timer_ns"] == 8
    assert row["tail_ns"] == 20
    assert row["callback_ns"] == 137
    assert row["cut_ns"] == 55 and row["cut_polls"] == 1
    assert row["retry_ns"] == 40 and row["retry_polls"] == 2
    assert row["return_ns"] == 42 and row["return_polls"] == 1
    assert row["extra_polls_without_timer"] == 2 and row["polls"] == 4
    for k in row:
        if k.endswith("_ns"):
            row[k] *= 1_000_000
    assert partition_ms(row) == dict(setup=15, callback=137, gap=8, tail=20, outside_driver=30)


@pytest.mark.parametrize(
    "key", ["callback_ns", "cut_ns", "retry_polls", "gap_ns", "driver_ns", "outside_driver_ns"]
)
def test_inconsistent_phase_totals_are_not_printed(key):
    row = read(*receipts())
    row[key] += 1
    with pytest.raises(AssertionError):
        partition_ms(row)


def test_separate_inter_poll_delay_and_tail_of_expired_command():
    row = dict(
        elapsedNs=100,
        abortNs=85,
        polls=2,
        backoff=[20],
        spans=[[2, 10, "error"], [45, 60, "retry"]],
    )
    costs = phases(row, "timeout", 121)
    assert costs["gap_ns"] == 35 and costs["gap_without_timer_ns"] == 0
    assert costs["error_polls"] == 1 and costs["retry_polls"] == 1
    assert costs["tail_ns"] == 40 and costs["cut_polls"] == 0
    assert costs["after_abort_ns"] == 15 and costs["aborts"] == 1


def test_abort_precedes_command_exit_and_freezes_the_pending_poll():
    host, driver = receipts()
    timeout = driver["rows"][0]
    timeout["abortNs"] = timeout["spans"][-1][1] = 85
    row = read(host, driver)
    assert row["cut_ns"] == 40 and row["callback_ns"] == 122
    assert row["after_abort_ns"] == 15 and row["tail_ns"] == 35
    partition_ms(row)


@pytest.mark.parametrize(
    "bad",
    [
        dict(abortNs=None),
        dict(abortNs=True),
        dict(abortNs=101),
        dict(abortNs=85, spans=[[10, 40, "retry"], [45, 90, "retry"]]),
        dict(abortNs=85, spans=[[10, 40, "retry"], [45, 80, "cut"]]),
        dict(loops=2),
        dict(late=1),
        dict(backoff=[20]),
        dict(budget=100),
    ],
)
def test_timeout_must_have_a_consistent_abort_marker_and_schedule(bad):
    host, driver = receipts()
    driver["rows"][0].update(bad)
    with pytest.raises(AssertionError):
        read(host, driver)


def test_success_cannot_have_a_cancellation():
    host, driver = receipts()
    driver["rows"][1]["abortNs"] = 75
    with pytest.raises(AssertionError):
        read(host, driver)


@pytest.mark.parametrize("kind", ["cut", "error"])
def test_failed_call_keeps_failure_even_at_zero_length_boundary(kind):
    row = dict(
        elapsedNs=42,
        abortNs=42 if kind == "cut" else None,
        polls=1,
        backoff=[],
        spans=[[42, 42, kind]],
    )
    costs = phases(row, "error", 42)
    assert costs["setup_ns"] == 42 and costs[kind + "_polls"] == 1
    assert costs["callback_ns"] == 0 and costs["return_polls"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        dict(elapsedNs=True),
        dict(elapsedNs=121),
        dict(elapsedNs=-1),
        dict(elapsedNs=0),
        dict(polls=1),
        dict(polls=True),
        dict(spans=None),
        dict(spans=[]),
        dict(spans=[[10, 40, "retry"], [45, 99, "cut"]]),
        dict(spans=[[10, 40, "retry"], [39, 100, "cut"]]),
        dict(spans=[[10, 9, "retry"], [45, 100, "cut"]]),
        dict(spans=[[True, 40, "retry"], [45, 100, "cut"]]),
        dict(spans=[[-1, 40, "retry"], [45, 100, "cut"]]),
        dict(spans=[[10, 40, "retry"], [45, 101, "error"]]),
        dict(spans=[[10, 40, "retry"], [45, None, None]]),
        dict(spans=[[10, 40, "cut"], [45, 100, "retry"]]),
        dict(spans=[[10, 40, "return"], [45, 100, "retry"]]),
        dict(spans=[[10, 40, "retry"], [45, 100, "return"]]),
        dict(spans=[[10, 40, "retry"], [45, 100, "other"]]),
        dict(spans=[[10, 40, "retry"], [45, 100, "cut", "extra"]]),
    ],
)
def test_bad_span_cannot_enter_aggregate(bad):
    host, driver = receipts()
    driver["rows"][0].update(bad)
    with pytest.raises(AssertionError):
        read(host, driver)


@pytest.mark.parametrize("kind", ["retry", "cut", "error"])
def test_success_must_have_a_completed_final_poll(kind):
    host, driver = receipts()
    driver["rows"][1]["spans"][-1] = [18, 80, kind]
    with pytest.raises(AssertionError):
        read(host, driver)


@pytest.mark.parametrize("fault", ["extra", "duplicate", "missing"])
def test_every_observed_command_is_consumed_exactly_once(fault):
    host, driver = receipts()
    rows = driver["rows"]
    if fault == "missing":
        rows.pop()
    else:
        rows.append(dict(rows[0], id=4 if fault == "extra" else 1))
    with pytest.raises(AssertionError):
        read(host, driver)


@pytest.mark.parametrize(
    "target,expected",
    [
        ("css='.banquet-summary .banquet-total dd'", "summary total"),
        ("css='.serving-metrics > span:first-child strong'", "first metric"),
        ("""css='section:has(>h2:text-is("Synthetic")) .banquet-row > span'""", "section row"),
        ("""css='section:has(>h2:text-is("Synthetic")) .banquet-row > span:visible'""", None),
        ("css='.banquet-summary .banquet-total dd' nth=1", None),
        ("css='.serving-metrics > span:last-child strong'", None),
    ],
)
def test_target_is_classified_only_by_the_complete_reviewed_shape(target, expected):
    assert family(target) == expected
