"""The per-attempt visibility total cannot stand in for one heading's probes."""

import pytest
from dashboard_report import LABELS, heading_entry, match_probes


def heading(**changes):
    return {
        "op": "expect_visible",
        "detail": LABELS[1],
        "ms": 220.0,
        "ok": True,
        "confirmation": [1000, 780_000],
        "visibility_probes": [2, 200, 201_100],
        **changes,
    }


def lookup(*rows, ops=None, ns=219_900_000):
    return heading_entry(dict(top=list(rows), ops=len(rows) if ops is None else ops), ns)


@pytest.mark.parametrize("probes", [[0, 0, 0], [1, 100, 100_015], [2, 200, 201_100]])
def test_exact_probes_not_borrowed_from_another_wait(probes):
    target = heading(visibility_probes=probes)
    sibling = heading(detail="other")
    assert lookup(sibling, target) is target
    match_probes(target, *probes)


@pytest.mark.parametrize(
    "probes",
    [
        [1, 200, 201_100],
        [2, 100, 201_100],
        [2, 200, 201_099],
        [2, 200, 201_100.0],
        [2, 200, 201_100, 0],
        (2, 200, 201_100),
        None,
    ],
)
def test_spare_time_in_the_group_cannot_mask_changed_heading(probes):
    with pytest.raises(AssertionError):
        match_probes(heading(visibility_probes=probes), 2, 200, 201_100)


@pytest.mark.parametrize(
    "bad",
    [
        dict(ok=1),
        dict(ok=False),
        dict(nested_in="outer"),
        dict(ms=True),
        dict(ms=219.9),
        dict(ms=220.01),
        dict(ms=float("nan")),
        dict(detail="other"),
        dict(op="click"),
        dict(confirmation=[True, 0]),
        dict(confirmation=[0, 0]),
        dict(confirmation=[1000, -1]),
        dict(confirmation=[1000, 780_101]),
        dict(confirmation=[1000, 779_948]),
        dict(confirmation=[1000]),
    ],
)
def test_invalid_saved_heading(bad):
    with pytest.raises(AssertionError):
        lookup(heading(**bad))


def test_ambiguous_or_misordered_sample():
    with pytest.raises(AssertionError):
        lookup(heading(), heading())
    with pytest.raises(AssertionError):
        lookup(heading(ms=219.0, detail="other"), heading())


def test_fast_call_outside_five_stays_in_denominator():
    others = [heading(detail="other") for _ in range(5)]
    assert lookup(*others, ops=6, ns=220_050_000) is None
    with pytest.raises(AssertionError):
        lookup(*others, ops=6, ns=220_050_001)
    with pytest.raises(AssertionError):
        lookup(*others, ops=5)
    with pytest.raises(AssertionError):
        lookup(*others[:-1], ops=6)


def test_elapsed_probe_clock_cannot_exceed_entire_confirmation():
    with pytest.raises(AssertionError):
        match_probes(heading(visibility_probes=[2, 200, 220_002]), 2, 200, 220_002)
