"""Laboratory controls for partitioning real wait_for spans without browser calls."""

import json
from hashlib import sha256
from itertools import count
from types import SimpleNamespace
from typing import Any

import pytest
import step_clock
from dashboard_report import LABELS, heading_calls
from native_waits import breakdown, check_heading, native_waits
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError


@pytest.fixture
def receipt(tmp_path):
    steps = [
        [1, 25, 25, {"wait_for": [2, 20, 1]}],
        [4, 17, 15, {}],
        [5, 20, 20, {"wait_for": [1, 9, 0]}],
    ]
    clock = json.dumps(steps).encode()
    (tmp_path / "step-clock.json").write_bytes(clock)
    spans = [[1, [[1, 15, "timeout"], [18, 5, "ok"]]], [5, [[2, 9, "ok"]]]]
    data = {"run": tmp_path.name, "clock": sha256(clock).hexdigest(), "waits": spans}

    def read():
        (tmp_path / "native-waits.json").write_text(json.dumps(data), encoding="utf-8")
        return native_waits(tmp_path, steps)

    return read, data


def test_positions_and_integer_totals_match(receipt):
    read, data = receipt
    assert read() == dict(data["waits"])


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(run="other"),
        lambda d: d.update(clock="other"),
        lambda d: d.update(private="bad"),
        lambda d: d["waits"].pop(),
        lambda d: d["waits"].reverse(),
        lambda d: d["waits"].append(False),
        lambda d: d["waits"][0].__setitem__(0, True),
        lambda d: d["waits"][0].__setitem__(0, 4),
        lambda d: d["waits"][0][1].pop(),
        lambda d: d["waits"][0][1].reverse(),
        lambda d: d["waits"][0][1].append([24, 1, "ok"]),
    ],
)
def test_foreign_or_missing_evidence(receipt, change):
    read, data = receipt
    change(data)
    with pytest.raises(AssertionError):
        read()


@pytest.mark.parametrize(
    "bad",
    [
        [15, 5, "ok"],
        [21, 5, "ok"],
        [18, 0, "ok"],
        [18, 4, "ok"],
        [18, 5, "timeout"],
        [18, 5, "error"],
        [18, 5, "private"],
        [18.0, 5, "ok"],
        [18, 5.0, "ok"],
        [18, True, "ok"],
        [18, 5, "ok", 1],
        None,
    ],
)
def test_overlap_duration_error_count_and_unknown_outcomes(receipt, bad):
    read, data = receipt
    data["waits"][0][1][-1] = bad
    with pytest.raises(AssertionError):
        read()


@pytest.mark.parametrize(
    "bad",
    [
        [[0, 10, "ok"], [20, 5, "timeout"]],
        [[0, 10, "error"], [20, 5, "ok"]],
        [[0, 10, "timeout"], [20, 5, "timeout"]],
        [[0, 10, "ok"], [20, 5, "ok"]],
    ],
)
def test_aggregate_cannot_turn_a_non_timeout_into_a_visibility_probe(bad):
    with pytest.raises(AssertionError):
        check_heading(bad)


def test_separate_native_clock_bounds_for_prefix_and_last_success():
    calls = [[100, 1000, "timeout"], [2100, 1500, "timeout"], [4100, 1500, "ok"]]
    check_heading(calls, 3, 5)
    with pytest.raises(AssertionError):
        check_heading(calls, 2, 5)
    with pytest.raises(AssertionError):
        check_heading(calls, 3, 4)
    with pytest.raises(AssertionError):
        check_heading(calls, 5, 5)
    with pytest.raises(AssertionError):
        check_heading(calls[-1:], 1, 2)


def test_report_distinguishes_time_in_driver_and_between_calls():
    rows = [[[5, 5000000, "ok"]]] + [
        [[0, 1000000, "timeout"], [3000000, i * 1000000, "ok"]] for i in range(1, 21)
    ]
    report = breakdown(rows)
    assert report["first_ms"] == [5]
    assert report["logins"] == 21 and report["remaining_native"]["n"] == 20
    group = report["including_first_by_count"][2]
    assert group["between"]["sum_ms"] == 40
    assert group["native"]["sum_ms"] == 230
    assert group["expired"]["sum_ms"] == 20
    assert group["by_position"][1] == {"n": 20, "sum_ms": 210, "median_ms": 10.5, "p95_ms": 19}


@pytest.mark.parametrize("mode", ["plain", "joined", "split"])
def test_heading_keeps_calls_outside_the_top_five(mode):
    events, expected, probes = [], {}, {}
    calls: dict[int, list[list[Any]]] = {}
    for i in range(24):
        seq = 2 * i + 2
        expected[seq] = (442 + i, 1)
        prefix = 200 if mode == "joined" else 100
        calls[seq] = [
            [0, 100000000, "timeout"],
            [101000000, prefix * 1000000, "timeout"],
            [(102 + prefix) * 1000000, 10000000, "ok"],
        ]
        probes[seq] = 101100 + prefix * 1000
        peak = dict(
            op="expect_visible",
            detail=LABELS[1],
            ok=True,
            ms=113.0 + prefix,
            confirmation=[1000, 887000 - prefix * 1000],
            visibility_probes=[2, 100 + prefix, probes[seq]],
        )
        top = [peak] if i else [dict(peak, detail="other") for _ in range(5)]
        events.extend(
            [
                dict(kind="step.start", step="s6", target=LABELS[1]),
                dict(kind="step.end", proof_id=str(i), seq=seq),
                dict(kind="test.waits", proof_id=str(i), ops=1 if i else 6, top=top),
            ]
        )
    measured = None if mode == "plain" else probes
    report = heading_calls(events, expected, calls, measured)
    assert report["all_native"]["n"] == 24
    calls[2][-1][0] += 2000000
    with pytest.raises(AssertionError):
        heading_calls(events, expected, calls, measured)


@pytest.mark.parametrize("detail", [True, False])
def test_record_only_one_native_dispatch_and_preserve_exceptions(tmp_path, monkeypatch, detail):
    ticks = count(100, 100)
    monkeypatch.setattr(step_clock, "perf_counter_ns", lambda: next(ticks))
    sent = []

    def emit(self, kind, **data):
        return SimpleNamespace(payload=data, seq=1 if kind == "step.start" else 2)

    def sync(self, request):
        sent.append(request)
        if error:
            raise error
        return 7

    async def wait_for() -> int:
        raise AssertionError("a fake coroutine must never run")

    monkeypatch.setattr(step_clock.EvidenceWriter, "emit", emit)
    monkeypatch.setattr(step_clock.SyncBase, "_sync", sync)
    writer = object.__new__(step_clock.EvidenceWriter)
    client = object.__new__(step_clock.SyncBase)
    with step_clock.observe(tmp_path, SimpleNamespace(_query=lambda: None), detail=detail):
        writer.emit("step.start", proof_id="private", step="s6", depth=0)
        for error in (PlaywrightTimeoutError("private"), Error("private"), None):
            request = wait_for()
            try:
                if error:
                    with pytest.raises(type(error)) as seen:
                        client._sync(request)
                    assert seen.value is error
                else:
                    assert client._sync(request) == 7
            finally:
                request.close()
        writer.emit("step.end", proof_id="private", step="s6", depth=0, children=0)
    assert len(sent) == 3
    steps = json.loads((tmp_path / "step-clock.json").read_bytes())
    assert steps[0][3]["wait_for"] == [3, 300, 2]
    path = tmp_path / "native-waits.json"
    assert path.exists() is detail
    offsets = tmp_path / "step-offsets.json"
    assert offsets.exists() is detail
    if detail:
        assert json.loads(offsets.read_bytes()) == {
            "run": tmp_path.name,
            "clock": json.loads(path.read_bytes())["clock"],
            "starts": [[2, 0]],
        }
        assert b"private" not in path.read_bytes()
        assert [c[2] for c in native_waits(tmp_path, steps)[2]] == ["timeout", "error", "ok"]
