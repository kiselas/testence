"""Aggregate timing can leave a workstation without carrying test or target details."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from testence import timing_aggregate
from testence.cli import main
from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.timing_aggregate import aggregate

PRIVATE = "opaque-company-label"


def parallel():
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
    events = [dict(kind="run.start", worker="controller", run_id=PRIVATE)]
    for i in range(4):
        worker = f"{PRIVATE}-{i}"
        events.append(dict(kind="run.start", worker=worker))
        elapsed = 0
        for j in range(250):
            test = f"test_{PRIVATE}_{i}_{j}"
            identity = dict(test=test, worker=worker, attempt_id="attempt-1")
            duration = (100 if j < 225 else 200) + 10 * i
            elapsed += duration
            events.append(dict(kind="test.start", **identity))
            for phase, ms in [("setup", 20), ("call", duration - 40), ("teardown", 10)]:
                events.append(dict(kind="test.phase", phase=phase, duration_ms=ms, **identity))
            events.append(dict(kind="api.request", duration_ms=4, url=PRIVATE, **identity))
            events.append(
                dict(
                    kind="test.waits",
                    by_op={"click": {"n": 2, "ms": 15}, PRIVATE: {"n": 1, "ms": 10}},
                    **identity,
                )
            )
            events.append(
                dict(
                    kind="test.end",
                    status="passed",
                    duration_ms=duration,
                    ts=(origin + timedelta(milliseconds=elapsed)).isoformat(),
                    **identity,
                )
            )
        events.append(dict(kind="run.end", worker=worker, duration_ms=elapsed, run_status="passed"))
    events.append(dict(kind="run.end", worker="controller", duration_ms=40000, run_status="passed"))
    return events


def test_operation_outcomes_sum_four_workers_without_raw_labels():
    events = parallel()
    for event in events:
        if event["kind"] == "test.waits":
            event.update(ops=3, waited_ms=25)
            event["by_op"]["click"]["outcomes"] = {
                "ok": {"n": 1, "ms": 5},
                "failed": {"n": 1, "ms": 10},
            }
    doc = aggregate(events)
    assert PRIVATE not in json.dumps(doc)
    split = doc["wait_outcomes"]
    assert split["ok"] == {"n": 1000, "ms": 5000}
    assert split["failed"] == {"n": 1000, "ms": 10000}
    assert split["unknown"] == {"n": 1000, "ms": 10000}
    assert split["by_op"]["other"]["unknown"] == split["unknown"]
    assert aggregate(events[:-1])["wait_outcomes"] is None


def test_four_workers_have_independent_clocks_and_no_raw_labels(monkeypatch):
    events = parallel()
    parsed = []
    parse = timing_aggregate._timestamp

    def counting(value):
        parsed.append(value)
        return parse(value)

    monkeypatch.setattr(timing_aggregate, "_timestamp", counting)
    report = aggregate(events)
    ends = [e["ts"] for e in events if e["kind"] == "test.end"]
    assert parsed == ends[249::250]
    assert PRIVATE not in json.dumps(report)
    assert report["wall_ms"] == 40000 and not report["issues"]
    assert report["attempts"] == 1000
    assert report["attempt_ms"] == 125000
    assert report["outside_attempt_ms"] == 35000
    assert report["attempt_overhead_ms"] == 10000
    assert report["longest_minus_mean_ms"] == 3750
    assert report["phases_ms"] == {"setup": 20000, "call": 85000, "teardown": 10000}
    assert report["operations"] == [
        {"name": "click", "ms": 15000, "n": 2000},
        {"name": "other", "ms": 10000, "n": 1000},
    ]
    assert report["api"] == [{"name": "request", "ms": 4000, "n": 1000}]
    assert report["polling"]["api_calls"] == 1000
    assert [w["polling"]["api_calls"] for w in report["workers"]] == [250] * 4
    first = report["workers"][0]
    assert first["first_decile_p50_ms"] == 100 and first["last_decile_p50_ms"] == 200
    assert first["p95_ms"] == 200
    for i, worker in enumerate(report["workers"]):
        order = worker["attempt_order"]
        assert order["first"]["n"] == 1 and order["first"]["ms"] == 100 + 10 * i
        assert order["first"]["phases"]["call"]["ms"] == 60 + 10 * i
        assert order["later"]["n"] == 249
        assert order["later"]["p50_ms"] == 100 + 10 * i
        assert order["later"]["p95_ms"] == 200 + 10 * i
        assert order["later"]["phases"]["setup"]["n"] == 249
        assert order["later"]["phases"]["call"]["p95_ms"] == 160 + 10 * i
        assert order["first"]["ms"] + order["later"]["ms"] == worker["attempt_ms"]
    assert first["finished_before_last_ms"] == 7500
    assert report["workers"][-1]["finished_before_last_ms"] == 0


@pytest.mark.parametrize("final", [None, "invalid", "2026-01-01T10:00:00"])
def test_missing_final_clock_never_uses_an_earlier_attempt(final):
    events = parallel()
    end = next(e for e in reversed(events) if e["kind"] == "test.end")
    end["ts"] = final
    report = aggregate(events)
    assert all(w["finished_before_last_ms"] is None for w in report["workers"])
    assert report["attempt_overhead_ms"] == 10000
    assert report["longest_minus_mean_ms"] == 3750


def test_finish_comparison_ignores_empty_workers_and_nonfinal_clocks():
    events = parallel()
    next(e for e in events if e["kind"] == "test.end").pop("ts")
    events[-1:-1] = [
        dict(kind="run.start", worker="idle"),
        dict(kind="run.end", worker="idle", duration_ms=10, run_status="passed"),
    ]
    report = aggregate(events)
    assert [w["finished_before_last_ms"] for w in report["workers"]] == [7500, 5000, 2500, 0, None]
    assert report["attempt_overhead_ms"] == 10000
    idle = report["workers"][-1]
    assert idle["attempt_ms"] == 0 and idle["p50_ms"] is idle["p95_ms"] is None


def test_controller_owns_wall_time_while_worker_owns_failure():
    events = [
        dict(kind="run.end", worker="gw0", duration_ms=50, run_status="failed", exit_code=1),
        dict(
            kind="run.end", worker="controller", duration_ms=130, run_status="passed", exit_code=0
        ),
    ]
    final = reconcile_events(events)[-1]
    assert final["run_status"] == "failed" and final["exit_code"] == 1
    assert final["duration_ms"] == 130
    assert "duration_ms" not in reconcile_events(events[:1])[-1]


def test_process_close_outlier_is_separate_from_parent_context_and_watchdog():
    events = parallel()
    for i, duration in enumerate((220, 230, 15100, 240)):
        worker = f"{PRIVATE}-{i}"
        where = next(
            j for j, e in enumerate(events) if e["kind"] == "run.end" and e["worker"] == worker
        )

        def note(phase, elapsed, **extra):
            return dict(
                kind="note",
                worker=worker,
                lifecycle_phase=phase,
                duration_ms=elapsed,
                text=PRIVATE,
                **extra,
            )

        events[where:where] = [
            note("browser.worker_close", duration + 40),
            note("context.close", 10, nested_in="browser.worker_close"),
            note("browser.process_close", duration, nested_in="browser.worker_close", ok=i != 2),
            note(
                "close.deadline_exceeded",
                15100,
                step="browser.process_close" if i == 2 else "context.close",
            ),
        ]
    report = aggregate(events)
    assert not report["issues"] and PRIVATE not in json.dumps(report)
    assert report["browser_close"] == {
        "n": 4,
        "ms": 15790,
        "min_ms": 220,
        "p50_ms": 235,
        "max_ms": 15100,
        "worker_exit_n": 4,
        "worker_exit_ms": 15790,
        "failed": 1,
        "deadline_exceeded": 1,
        "missing_duration": 0,
    }
    assert report["workers"][2]["browser_close"]["max_ms"] == 15100
    assert report["workers"][2]["browser_close"]["deadline_exceeded"] == 1
    assert report["workers"][1]["browser_close"]["deadline_exceeded"] == 0
    assert report["attempt_ms"] == 125000 and report["outside_attempt_ms"] == 35000


def test_many_closes_on_one_worker_missing_samples_and_no_synthetic_controller_worker():
    events = parallel()
    assert aggregate(events)["browser_close"]["max_ms"] is None
    rows = [
        dict(
            kind="note",
            worker=PRIVATE + "-0",
            lifecycle_phase="browser.process_close",
            duration_ms=value,
            nested_in="browser.close",
        )
        for value in (105, 200, 600, False, -20, PRIVATE)
    ]
    extra = dict(
        kind="note", worker="controller", lifecycle_phase="browser.process_close", duration_ms=150
    )
    report = aggregate([*events[:-1], *rows, extra, events[-1]])
    assert PRIVATE not in json.dumps(report)
    assert len(report["workers"]) == 4
    assert report["browser_close"]["p50_ms"] == 175
    assert report["browser_close"]["missing_duration"] == 3
    first = report["workers"][0]["browser_close"]
    assert first["n"] == 3 and first["ms"] == 905 and first["p50_ms"] == 200
    assert first["worker_exit_ms"] is None and not first["worker_exit_n"]
    assert "browser_close" not in report["workers"][1]


@pytest.mark.parametrize(
    "fault", ["worker.crash", "ledger.damage", "truncated", "missing_time", "missing_worker_end"]
)
def test_unreliable_capacity_is_unknown(fault):
    events = parallel()
    if fault == "truncated":
        events.pop()
    elif fault == "missing_worker_end":
        events.pop(-2)
    elif fault == "missing_time":
        del next(e for e in events if e["kind"] == "test.end")["duration_ms"]
    else:
        events.insert(-1, dict(kind=fault, error=PRIVATE))
    report = aggregate(events)
    assert report["issues"]
    assert report["outside_attempt_ms"] is None
    assert report["longest_minus_mean_ms"] is None
    assert report["workers"][0]["finished_before_last_ms"] is None
    assert all(w["attempt_order"] is None for w in report["workers"])
    if fault == "truncated":
        assert report["wall_ms"] is None
    assert PRIVATE not in json.dumps(report)


def test_cli_numeric_summary_and_retry_cost(tmp_path, capsys):
    with EvidenceWriter(tmp_path, run_id=PRIVATE, worker="") as writer:
        writer.emit("run.start", fingerprint={"path": PRIVATE})
        for i in (1, 2):
            writer.bind_test(
                PRIVATE,
                identity={"case_id": "case", "variant_id": "default", "attempt_id": f"attempt-{i}"},
            )
            writer.emit("test.start", test=PRIVATE)
            writer.emit("api.request", test=PRIVATE, duration_ms=1)
            writer.emit("api.request", test=PRIVATE, duration_ms=2, attempts=3)
            writer.emit("oracle", test=PRIVATE, observation={"attempts": 3, "elapsed_ms": 10})
            writer.emit("test.phase", test=PRIVATE, phase="call", duration_ms=85)
            writer.emit("note", test=PRIVATE, lifecycle_phase=PRIVATE, duration_ms=12)
            writer.emit(
                "test.end",
                test=PRIVATE,
                status="failed" if i == 1 else "passed",
                rerun=i == 1,
                duration_ms=100,
            )
        writer.emit("run.end", duration_ms=400, run_status="passed")
    directory = str(writer.run_dir)
    assert main(["timing", directory, "--aggregate"]) == 0
    raw = capsys.readouterr().out
    assert PRIVATE not in raw and directory not in raw
    report = json.loads(raw)
    assert report["workers"][0]["repeated_ms"] == 100
    order = report["workers"][0]["attempt_order"]
    assert order["first"]["ms"] == order["later"]["ms"] == 100
    assert order["first"]["phases"]["setup"]["ms"] is None
    assert order["later"]["phases"]["call"]["p50_ms"] == 85
    assert report["polling"]["api_calls"] == 6
    assert report["polling"]["repeated_ms"] == 20
    assert report["attempt_overhead_ms"] is None
    assert report["attempts"] == 2
    assert report["lifecycle"] == [{"name": "other", "n": 2, "ms": 24}]
    assert main(["timing", directory, directory, "--aggregate"]) == 2
    assert main(["timing", str(tmp_path / "missing"), "--aggregate"]) == 2


def _timed_events(*events):
    return [
        {"kind": "run.start"},
        {"kind": "test.start", "test": PRIVATE, "attempt_id": "one"},
        *({"test": PRIVATE, "attempt_id": "one", **event} for event in events),
        {
            "kind": "test.end",
            "test": PRIVATE,
            "attempt_id": "one",
            "status": "passed",
            "duration_ms": 1000,
        },
        {"kind": "run.end", "run_status": "passed", "duration_ms": 1100},
    ]


def test_single_attempt_preserves_zero_and_distinguishes_absent_phases():
    events = _timed_events(dict(kind="test.phase", phase="call", duration_ms=0))
    order = aggregate(events)["workers"][0]["attempt_order"]
    assert order["first"]["phases"]["call"]["ms"] == 0
    assert order["first"]["phases"]["setup"]["n"] == 0
    assert order["later"]["n"] == 0 and order["later"]["p95_ms"] is None
    assert order["later"]["phases"]["call"]["ms"] is None


@pytest.mark.parametrize("damage", ["test", "variant_id", "attempt_id", "duplicate", "missing"])
def test_bad_order_never_relabels_a_later_attempt_as_first(damage):
    events = _timed_events(dict(kind="test.phase", phase="setup", duration_ms=100))
    second = [dict(e, attempt_id="two") for e in events[1:-1]]
    second[1]["duration_ms"] = 20
    events[-1:-1] = second
    if damage == "missing":
        del events[3]["duration_ms"]
    elif damage == "duplicate":
        events.insert(2, events[2].copy())
    else:
        events[2][damage] = "unexpected"
    events[-1]["duration_ms"] = 2500
    report = aggregate(events)
    assert report["workers"][0]["attempt_order"] is None
    assert PRIVATE not in json.dumps(report)


def _two_attempts():
    events = _timed_events(
        dict(kind="test.phase", phase="setup", duration_ms=25),
        dict(kind="test.phase", phase="call", duration_ms=900),
        dict(kind="test.phase", phase="teardown", duration_ms=50),
    )
    events[-1:-1] = [dict(e, attempt_id="two") for e in events[1:-1]]
    for event in events[1:-1]:
        event.update(
            project_id="p",
            case_id="c",
            variant_id="v",
            proof_id=event["attempt_id"],
            run_id="r",
            run="r",
            nodeid="file::" + PRIVATE,
        )
    events[-1]["duration_ms"] = 2200
    return events


@pytest.mark.parametrize(
    "damage",
    [
        "balanced_duplicate",
        "overspend",
        "synthetic",
        "project_id",
        "case_id",
        "variant_id",
        "attempt_id",
        "proof_id",
        "run_id",
        "run",
        "nodeid",
        "test",
    ],
)
def test_totals_cannot_hide_cross_attempt_phase_damage(damage):
    events = _two_attempts()
    assert aggregate(events)["attempt_overhead_ms"] == 50
    first, second = [e for e in events if e.get("phase") == "setup"]
    if damage == "balanced_duplicate":
        events.remove(second)
        events.insert(2, first.copy())
    elif damage == "overspend":
        # The total still fits inside two seconds, but the first attempt does not.
        first["duration_ms"] = 51
        second["duration_ms"] = 0
    elif damage == "synthetic":
        first["synthetic"] = True
    else:
        first[damage] = "foreign"
    report = aggregate(events)
    assert report["workers"][0]["phase_samples"] == {"setup": 2, "call": 2, "teardown": 2}
    assert report["workers"][0]["attempt_order"] is None
    assert report["attempt_overhead_ms"] is None
    assert report["attempt_ms"] == 2000 and report["wall_ms"] == 2200
    assert PRIVATE not in json.dumps(report)


def test_rounding_tolerance_is_per_attempt_and_does_not_change_percentiles():
    events = _two_attempts()
    first, second = [e for e in events if e["kind"] == "test.end"]
    first["duration_ms"] = 1025.2
    second["duration_ms"] = 974.8
    report = aggregate(events)
    row = report["workers"][0]
    assert report["attempt_overhead_ms"] == 50
    assert row["p50_ms"] == 1000 and row["p95_ms"] == 1025.2
    assert row["attempt_order"]["first"]["p50_ms"] == 1025.2
    assert row["attempt_order"]["later"]["p50_ms"] == 974.8


def test_numeric_variant_is_not_a_string_even_if_the_entire_attempt_agrees():
    events = _two_attempts()
    for event in events[1:-1]:
        event["variant_id"] = 1
    report = aggregate(events)
    assert report["workers"][0]["attempt_order"] is None
    assert report["attempt_overhead_ms"] is None


def test_repeated_proof_suppresses_overhead_even_when_each_phase_matches():
    events = _two_attempts()
    for event in events[1:-1]:
        event["proof_id"] = "same"
    report = aggregate(events)
    assert report["attempt_timing"] is None
    assert report["attempt_overhead_ms"] is None


def _request(**data):
    return dict(kind="api.request", duration_ms=2, url=PRIVATE, **data)


def _observed(attempts, ms):
    return dict(
        kind="oracle",
        observation=dict(attempts=attempts, elapsed_ms=ms, reason=PRIVATE),
        persistence={"calls": 999, "read_id": PRIVATE},
    )


def test_polling_distinguishes_api_calls_from_observation_attempts():
    report = aggregate(
        _timed_events(
            _request(),
            _observed(1, 0),
            _request(),
            _request(attempts=2),
            _observed(1, 10),
            _request(write_id=PRIVATE),
            _request(write_id=PRIVATE, attempts=8),
            _observed(4, 500.4),
            dict(kind="oracle", ok=True),
        )
    )
    assert not report["issues"] and PRIVATE not in json.dumps(report)
    assert report["api"] == [{"name": "request", "ms": 10, "n": 5}]
    assert (
        report["polling"]
        == report["workers"][0]["polling"]
        == {
            "api_events": 5,
            "api_calls": 11,
            "folded_calls": 6,
            "invalid_polls": 0,
            "observations": 3,
            "attempts": 6,
            "elapsed_ms": 510.4,
            "repeated": 1,
            "repeated_ms": 500.4,
            "missing_duration": 0,
            "invalid_attempts": 0,
        }
    )


@pytest.mark.parametrize("bad", [True, 1, -3, 2.5, None, PRIVATE, 10**30])
def test_bad_poll_count_is_not_an_estimate(bad):
    report = aggregate(_timed_events(_request(), _request(attempts=bad)))
    assert PRIVATE not in json.dumps(report)
    row = report["polling"]
    assert row["invalid_polls"] == 1 and row["api_events"] == 2
    assert row["api_calls"] is row["folded_calls"] is None


def test_incomplete_or_unpaired_poll_has_no_total():
    for other in ({"write_id": "different"}, {"attempt_id": "other"}, {"test": "other"}):
        row = aggregate(_timed_events(_request(**other), _request(attempts=5)))["polling"]
        assert row["api_calls"] is None and row["invalid_polls"] == 1
    broken = aggregate(_timed_events(_request(), _request(attempts=5))[:-1])
    assert broken["issues"] and broken["polling"]["api_calls"] is None
    assert broken["workers"][0]["polling"]["api_calls"] is None


def test_missing_observation_data_is_not_zero():
    row = aggregate(_timed_events())["polling"]
    assert row["observations"] == 0 and row["elapsed_ms"] is None
    assert aggregate(_timed_events(_observed(1, 0)))["polling"]["elapsed_ms"] == 0
    report = aggregate(
        _timed_events(
            _observed(True, 2), _observed(2, -1), dict(kind="oracle", observation=PRIVATE)
        )
    )
    assert PRIVATE not in json.dumps(report)
    row = report["polling"]
    assert row["missing_duration"] == 2 and row["invalid_attempts"] == 2
    assert row["elapsed_ms"] is row["repeated_ms"] is row["attempts"] is None


def test_untimed_requests_still_count_and_missing_oracle_times_stay_unknown():
    events = _timed_events({"kind": "api.request"}, _request(attempts=3), _observed(3, None))
    report = aggregate(events)
    assert report["api"] == [{"name": "request", "ms": 2, "n": 1}]
    row = report["polling"]
    assert row["api_calls"] == 3 and row["api_events"] == 2
    assert row["attempts"] == 3 and row["repeated"] == 1
    assert row["missing_duration"] == 1 and row["repeated_ms"] is None


def test_poll_marker_cannot_use_another_workers_or_previous_tests_first_read():
    events = parallel()
    request = next(e for e in events if e["kind"] == "api.request" and e["worker"].endswith("-1"))
    request["attempts"] = 4
    report = aggregate(events)
    assert report["polling"]["api_calls"] is None
    assert report["workers"][0]["polling"]["api_calls"] == 250
    assert report["workers"][1]["polling"]["invalid_polls"] == 1
    first = _timed_events(_request())
    second = _timed_events(_request(attempts=4))
    second[-1]["duration_ms"] = 3000
    combined = aggregate(first[:-1] + second[1:])
    assert combined["polling"]["invalid_polls"] == 1


def test_router_probe_summary_covers_the_whole_ledger_and_ranks_local_tests(tmp_path, monkeypatch):
    from time import perf_counter

    from testence import pytest_plugin, timing

    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    writer = EvidenceWriter(tmp_path, run_id="routes", worker="")
    writer.emit("run.start")

    def record(name, entries):
        writer.emit("test.start", test=name)
        pytest_plugin._emit_waits(writer, name, entries, perf_counter())
        duration = sum(e["ms"] for e in entries) + 10
        writer.emit("test.phase", test=name, phase="call", duration_ms=duration)
        writer.emit("test.end", test=name, status="passed", duration_ms=duration)

    probe = dict(op="open(navigate)", detail=PRIVATE, ok=True)
    record("direct", [dict(op="goto", ms=6000, detail=PRIVATE, ok=True)])
    record(
        "many",
        [
            *[dict(probe, router_probe="fallback", ms=501.1) for _ in range(7)],
            dict(probe, router_probe="mutation", ms=510),
            dict(probe, router_probe="fallback", ms=20, ok=False),
            dict(probe, router_probe=PRIVATE, ms=0),
            dict(probe, router_probe="mutation", ms=15, nested_in="outer"),
        ],
    )
    record("one", [dict(probe, router_probe="fallback", ms=500.2)])
    writer.emit("run.end", duration_ms=12000)
    writer.close()
    expected = {
        "fallback": {"n": 8, "ms": 4007.9},
        "mutation": {"n": 1, "ms": 510},
        "error": {"n": 1, "ms": 20},
        "unknown": {"n": 1, "ms": 0},
    }
    doc = timing.load(writer.run_dir)
    assert doc["router_probes"] == expected
    assert doc["waited_ms"] == 10537.9
    assert doc["by_test"][0]["router_probes"]["fallback"]["n"] == 0
    assert doc["by_test"][1]["router_probes"]["fallback"]["n"] == 7
    assert timing.compare(doc, doc)["after"]["router_probes"] == expected
    text = timing.render(doc, top=1)
    assert "7 probes  many" in text and "unknown outcome: 1" in text
    assert "Review goto()" in text and "Keep UI actions" in text
    assert "Check router fallbacks" in timing.render(doc)
    from testence.timing_aggregate import load_aggregate

    report = load_aggregate(writer.run_dir)
    assert not report["issues"] and PRIVATE not in json.dumps(report)
    assert report["router_probes"] == report["workers"][0]["router_probes"] == expected
    assert report["operations"] == [
        {"name": "goto", "ms": 6000, "n": 1},
        {"name": "open(navigate)", "ms": 4537.9, "n": 11},
    ]


def test_old_router_probes_stay_unknown_even_with_goto_and_top_five():
    event = dict(
        kind="test.waits",
        by_op={"open(navigate)": {"n": 2, "ms": 1001}, "goto": {"n": 2, "ms": 50}},
        top=[dict(op="open(navigate)", router_probe="fallback", ms=501)],
    )
    events = _timed_events(event)
    row = aggregate(events)["router_probes"]
    assert row["unknown"] == {"n": 2, "ms": 1001}
    assert row["fallback"] == {"n": 0, "ms": 0}
    assert aggregate(events[:-1])["router_probes"] is None


@pytest.mark.parametrize(
    "broken",
    [
        {},
        None,
        {"fallback": None},
        {PRIVATE: {"n": 1, "ms": 501}},
        {"fallback": {"n": True, "ms": 501}},
        {"fallback": {"n": 1, "ms": float("nan")}},
        {"fallback": {"n": 2, "ms": 501}},
        {"fallback": {"n": 1, "ms": 500}},
    ],
)
def test_bad_router_split_cannot_invent_savings(broken):
    event = dict(
        kind="test.waits", by_op={"open(navigate)": {"n": 1, "ms": 501}}, router_probes=broken
    )
    result = aggregate(_timed_events(event))
    assert result["router_probes"] is result["workers"][0]["router_probes"] is None
    assert result["operations"] == [{"name": "open(navigate)", "n": 1, "ms": 501}]
    assert PRIVATE not in json.dumps(result)


def test_router_probe_cost_is_local_to_each_worker():
    events = parallel()
    for e in events:
        if e["kind"] == "test.waits":
            total = {"n": 1, "ms": 40.1}
            e["by_op"]["open(navigate)"] = total
            if e["worker"].endswith("-1"):
                e["router_probes"] = {"fallback": total}
    result = aggregate(events)
    assert result["router_probes"]["fallback"] == {"n": 250, "ms": 10025}
    assert result["router_probes"]["unknown"] == {"n": 750, "ms": 30075}
    assert [w["router_probes"]["fallback"]["n"] for w in result["workers"]] == [0, 250, 0, 0]
