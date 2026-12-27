"""Receipt integrity checks. Times in this file are fabricated, never benchmark data."""

import pytest
from pulse_report import ARMS, CASES, assess, compare

MS = 1_000_000


def example(duplicate=False):
    case = CASES[int(duplicate)]
    name, kind, delay, _ = case
    mark = dict(
        name=name,
        kind=kind,
        delay=delay,
        clicks=1,
        trusted=True,
        initial=["Old"],
        final=["Ready" if duplicate else "Old"],
        click=6,
        open=50,
        close=65,
        samples=[[50, ["Ready"] * (2 if duplicate else 1)]],
    )
    trial = dict(
        name=name,
        mark=mark,
        before=1009,
        starts=[[[7], 1010 * MS]],
        outcome="passed" if duplicate else "failed",
        clocks=[[1000 + i, i, 1000 + i] for i in (0, 1, 2, 200, 201, 202)],
    )
    calls = [[100, [7], 90 * MS, "ok" if duplicate else "timeout"]]
    driver = {
        7: dict(
            elapsedNs=88 * MS,
            spans=[
                [5 * MS, 10 * MS, "retry"],
                [70 * MS, 80 * MS, "return" if duplicate else "retry"],
            ],
        )
    }
    return case, trial, calls, driver


@pytest.mark.parametrize("duplicate", [True, False])
def test_missed_duplicate_or_single_must_not_pass_the_gate(duplicate):
    row = assess(*example(duplicate))
    assert row["missed"] and row["between"] and row["starts_early"]
    assert row["duration_ms"] == 15


@pytest.mark.parametrize("duplicate", [True, False])
def test_detection_requires_a_possible_callback(duplicate):
    case, trial, calls, driver = example(duplicate)
    trial["outcome"] = "inconclusive" if duplicate else "passed"
    calls[0][-1] = "error" if duplicate else "ok"
    driver[7]["spans"][-1][-1] = "error" if duplicate else "return"
    with pytest.raises(AssertionError):
        assess(case, trial, calls, driver)
    driver[7]["spans"][-1][:2] = [44 * MS, 52 * MS]
    row = assess(case, trial, calls, driver)
    assert not row["missed"] and not row["between"]


@pytest.mark.parametrize("edge", ["entry", "exit", "transport"])
def test_possible_overlap_keeps_the_cause_open(edge):
    case, trial, calls, driver = example()
    if edge == "entry":
        driver[7]["spans"][1][0] = 57 * MS
    elif edge == "exit":
        driver[7]["spans"][0][1] = 36 * MS
    else:
        calls[0][2] += 30 * MS
    row = assess(case, trial, calls, driver)
    assert row["missed"] and not row["between"]


@pytest.mark.parametrize("kind", ["cut", "retry", "return"])
def test_a_duplicate_requires_a_terminal_selector_error(kind):
    case, trial, calls, driver = example(True)
    trial["outcome"] = "inconclusive"
    calls[0][-1] = "error"
    driver[7]["spans"][-1] = [44 * MS, 52 * MS, kind]
    with pytest.raises(AssertionError, match="wrong final"):
        assess(case, trial, calls, driver)


def test_only_the_terminal_callback_can_confirm_the_state():
    case, trial, calls, driver = example()
    trial["outcome"] = "passed"
    calls[0][-1] = "ok"
    driver[7]["spans"] = [[42 * MS, 48 * MS, "retry"], [70 * MS, 80 * MS, "return"]]
    with pytest.raises(AssertionError, match="final callback"):
        assess(case, trial, calls, driver)


@pytest.mark.parametrize("cut", [True, False])
def test_cancellation_can_leave_an_outstanding_read_across_commands(cut):
    case, trial, calls, driver = example(True)
    trial["starts"] = [[[6], 1010 * MS], [[7], 1080 * MS]]
    calls[:] = [[15, [6], 17 * MS, "timeout"], [85, [7], 20 * MS, "ok"]]
    driver[6] = dict(elapsedNs=16 * MS, spans=[[MS, 15 * MS, "cut" if cut else "retry"]])
    driver[7] = dict(elapsedNs=18 * MS, spans=[[MS, 16 * MS, "return"]])
    row = assess(case, trial, calls, driver)
    assert row["missed"] and row["pending"] is cut and row["between"] is not cut


@pytest.mark.parametrize("bounds", [(3, 20), (70, 80)])
def test_the_interval_before_or_after_all_callbacks_is_not_a_gap(bounds):
    case, trial, calls, driver = example()
    driver[7]["spans"] = [[bounds[0] * MS, bounds[1] * MS, "retry"]]
    row = assess(case, trial, calls, driver)
    assert row["missed"] and not row["between"]


def test_an_uncertain_end_blocks_attribution_but_preserves_the_miss():
    case, trial, calls, driver = example()
    calls[0][2] = 39 * MS
    driver[7] = dict(elapsedNs=38 * MS, spans=[[MS, 20 * MS, "retry"]])
    row = assess(case, trial, calls, driver)
    assert row["missed"] and not row["between"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(name="other"),
        dict(kind="single"),
        dict(delay=44),
        dict(clicks=2),
        dict(clicks=True),
        dict(trusted=1),
        dict(trusted=False),
        dict(initial=["Ready"]),
        dict(final=["Old"]),
        dict(click=49),
        dict(open=3),
        dict(close=51),
        dict(close=201),
        dict(samples=[]),
        dict(samples=[[50, ["Ready"]]]),
        dict(samples=[[50, [None, "Ready"]]]),
        dict(samples=[[65, ["Ready", "Ready"]]]),
        dict(samples=[[50, ["Ready", "Ready"]]] * 2),
    ],
)
def test_bad_duplicate_witness_is_not_a_usable_comparison(bad):
    case, trial, calls, driver = example(True)
    trial["mark"].update(bad)
    with pytest.raises((AssertionError, ValueError)):
        assess(case, trial, calls, driver)


@pytest.mark.parametrize(
    "fault",
    ["clock", "unstable", "late", "missing", "wrong", "outside", "order", "short", "outcome"],
)
def test_reject_uncertain_or_unrelated_measurements(fault):
    case, trial, calls, driver = example()
    if fault == "clock":
        trial["clocks"].pop()
    elif fault == "unstable":
        trial["clocks"][3][1] -= 20
    elif fault == "late":
        trial["starts"][0][1] = 1048 * MS
    elif fault == "missing":
        trial["starts"].clear()
    elif fault == "wrong":
        trial["starts"][0][0] = [8]
    elif fault == "outside":
        calls[0][2] = 200 * MS
    elif fault == "order":
        trial["before"] = 1011
    elif fault == "short":
        calls[0][2] = 87 * MS
    else:
        trial["outcome"] = "inconclusive"
    with pytest.raises((AssertionError, ValueError)):
        assess(case, trial, calls, driver)


def batches():
    return [
        (mode, str(i), [dict(name=k[0], missed=False, starts_early=True) for k in CASES])
        for i, mode in enumerate(ARMS)
    ]


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_one_miss_in_any_arm_survives_the_comparison(index):
    runs = batches()
    assert compare(runs) == []
    runs[index][2][1]["missed"] = True
    assert compare(runs) == [(index, ARMS[index], CASES[1][0])]


@pytest.mark.parametrize(
    "fault", ["order", "session", "missing", "extra", "position", "flag", "late"]
)
def test_no_silent_exclusion_or_arm_reuse(fault):
    runs = batches()
    if fault == "order":
        runs.reverse()
        runs[0], runs[1] = runs[1], runs[0]
    elif fault == "session":
        runs[2] = runs[1]
    elif fault == "missing":
        runs.pop()
    elif fault == "extra":
        runs[0][2].append(runs[0][2][0])
    elif fault == "position":
        runs[0][2].reverse()
    elif fault == "flag":
        runs[0][2][0]["missed"] = 0
    else:
        runs[0][2][0]["starts_early"] = False
    with pytest.raises((AssertionError, ValueError)):
        compare(runs)
