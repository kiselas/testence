"""Score a single trusted click and one exact text check on a temporary UI state."""

from poll_report import integer

from bench.outcome_timeline import RESOLUTION_MS, offset, ordered

# Four offsets sample different alignments with the optional 20 ms driver timer.
CASES = tuple(
    (f"{kind}-{delay}-{frames}", kind, delay, frames)
    for delay, frames in ((31, 1), (44, 1), (58, 1), (72, 1), (44, 3))
    for kind in ("single", "duplicate")
)
ARMS = ("split", "paced", "paced", "split")


def window(trial, case):
    """Bound the pulse relative to the host without guessing one-way latency."""
    name, kind, delay, frames = case
    assert trial["name"] == name
    mark = trial["mark"]
    assert mark["name"] == name and mark["kind"] == kind and integer(mark["delay"]) == delay
    assert integer(mark["clicks"]) == 1 and mark["trusted"] is True
    assert mark["initial"] == ["Old"]
    expected = ["Ready"] * (2 if kind == "duplicate" else 1)
    assert mark["final"] == (["Ready"] if kind == "duplicate" else ["Old"])
    samples = mark["samples"]
    assert len(samples) == frames and all(texts == expected for _, texts in samples)
    clocks = trial["clocks"]
    low, high = offset(clocks)
    click, opened, closed = mark["click"], mark["open"], mark["close"]
    ordered(clocks[2][1], click, opened, *(at for at, _ in samples), closed, clocks[3][1])
    times = [at for at, _ in samples] + [closed]
    assert all(a < b for a, b in zip(times, times[1:]))
    assert opened - click >= delay - 2 * RESOLUTION_MS
    # Include quantization of the event timestamps as well as that of the probes.
    left = opened + low - RESOLUTION_MS
    right = closed + high + RESOLUTION_MS
    assert closed - opened > 2 * RESOLUTION_MS
    return left, right, opened + high + RESOLUTION_MS


def assess(case, trial, calls, driver):
    """Require a window inside the wait budget. Bound every potential callback."""
    left, right, latest_open = window(trial, case)
    first, last = trial["clocks"][2][2], trial["clocks"][3][0]
    possible = []
    pending = False
    previous = first
    starts = trial["starts"]
    assert calls
    for (ids, start), (_, keys, elapsed, _) in zip(starts, calls, strict=True):
        assert ids == keys and len(ids) == 1
        row = driver[integer(ids[0], 1)]
        entry = integer(start, 1) / 1e6
        exit_ms = (start + integer(elapsed, 1)) / 1e6
        ordered(previous, entry, exit_ms, last)
        previous = exit_ms
        # The driver duration lies somewhere inside the Python call. Give
        # each callback ALL the transport uncertainty on both sides.
        slack = elapsed - row["elapsedNs"]
        assert slack >= 0
        for begin, end, kind in row["spans"]:
            earliest = (start + begin) / 1e6
            possible.append((earliest, (start + slack + end) / 1e6))
            # An aborted callback can still have outstanding renderer work.
            # The response does not supply an upper bound on that work.
            if kind == "cut" and earliest <= right:
                pending = True
    assert possible
    first_call = starts[0][1] / 1e6
    assert left > first_call, "pulse may predate the wait"
    assert right < trial["before"] + 1000, "pulse may exceed the deadline"
    ordered(first, trial["before"], first_call)
    assert previous >= left, "wait ended before the pulse"
    outcome = trial["outcome"]
    if case[1] == "duplicate":
        assert outcome in ("passed", "inconclusive")
        missed = outcome == "passed"
    else:
        assert outcome in ("passed", "failed")
        missed = outcome == "failed"
    if not missed:
        expected = "error" if case[1] == "duplicate" else "return"
        assert row["spans"][-1][2] == expected, "wrong final callback result"
        start_ms, end_ms = possible[-1]
        assert start_ms <= right and end_ms >= left, "detection outside final callback bounds"
    # Distinguish an interval strictly between two polls from a state that
    # might predate the first poll or outlast the wait. Count every miss.
    between = (
        missed
        and not pending
        and previous >= right
        and possible[0][1] < left
        and possible[-1][0] > right
        and all(end < left or start > right for start, end in possible)
    )
    starts_early = latest_open < first_call + 100
    return dict(
        name=case[0],
        missed=missed,
        between=between,
        pending=pending,
        starts_early=starts_early,
        duration_ms=trial["mark"]["close"] - trial["mark"]["open"],
        outcome=outcome,
    )


def compare(arms):
    """Never cancel one missed state with a detection in another run."""
    misses = []
    sessions = set()
    for i, ((mode, session, rows), expected) in enumerate(zip(arms, ARMS, strict=True)):
        assert mode == expected and session not in sessions
        sessions.add(session)
        for case, row in zip(CASES, rows, strict=True):
            assert row["name"] == case[0]
            assert row["starts_early"] is True, "pulse may start outside the comparison window"
            assert type(row["missed"]) is bool
            if row["missed"]:
                misses.append((i, mode, case[0]))
    return misses
