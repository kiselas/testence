"""Synthetic session.scale timing and rejection controls."""

import pytest

from bench.session_timeline import LIFECYCLE, OPS, PHASES, READS, edges, samples, windows


def test_process_edges_and_clock_movement():
    clock = dict(
        start_utc_ns=10_000_000,
        exit_utc_ns=110_000_000,
        pytest_ms=100,
        through_ci_ms=106,
        evaluate_ci_ms=5,
    )
    workers = [(25, 80), (27, 85)]
    row = edges(clock, (20, 90), workers)
    assert row == {
        "clock_delta_ms": 0,
        "launch_to_controller_ms": 10,
        "controller_to_workers_ms": 5,
        "workers_ms": 60,
        "worker_finish_spread_ms": 5,
        "workers_to_controller_end_ms": 5,
        "controller_end_to_exit_ms": 20,
        "last_worker_to_ci_start_ms": 26,
        "pytest_ms": 100,
        "evaluate_ci_ms": 5,
        "through_ci_ms": 106,
    }
    with pytest.raises(AssertionError):
        edges(clock, (26, 90), workers)
    with pytest.raises(AssertionError):
        edges({**clock, "pytest_ms": 92}, (20, 90), workers)


def test_late_stall_survives_uneven_workers_and_expensive_bookends():
    def worker(interior, delay):
        return [{"click": ms} for ms in [900, *([10] * (interior - 1)), delay, 800]]

    result = windows([worker(8, 110), worker(20, 10)])
    assert result["all"]["n"] == 32
    assert result["all"]["ms"]["click"]["max"] == 900
    assert result["early"]["n"] == result["late"]["n"] == 3
    assert result["early"]["ms"]["click"]["p95"] == 10
    assert result["late"]["ms"]["click"]["p95"] == 110
    assert result["workers"][0]["late"]["ms"]["click"]["p50"] == 110
    assert result["workers"][1]["late"]["ms"]["click"]["p50"] == 10


def ledger():
    def event(kind, **fields):
        ms = 12 if fields.get("phase") == "call" else 1
        return dict(kind=kind, test="case", variant_id="a", duration_ms=ms, **fields)

    return [
        event("test.start"),
        dict(kind="note", test="", lifecycle_phase="page.create", duration_ms=999),
        *(event("note", lifecycle_phase=p) for p in LIFECYCLE),
        *(event("test.phase", phase=p, status="passed") for p in PHASES),
        *(event("api.request", method=m, status=s) for m, s in READS),
        event("step.end", status="ok"),
        event("step.end", status="ok"),
        *(
            event("step.end", status="ok", operation={"method": m, "dispatch": "returned"})
            for m in ("fill", "click", "expect_text")
        ),
        event("test.waits", by_op={k: {"ms": 2, "n": n} for k, n in OPS.items()}),
        event("test.end"),
    ]


def test_one_page_per_variant_without_worker_page():
    row = samples(ledger())["a"]
    assert row["page.create"] == 1 and row["api"] == 4 and row["expect_text"] == 2
    assert row["ui_steps"] == 5 and row["outside_steps_and_api"] == 3


@pytest.mark.parametrize(
    "kind", ["test.phase", "step.end", "api.request", "test.waits", "test.end", "note"]
)
def test_missing_or_duplicate_measurement_is_not_a_fast_sample(kind):
    rows = ledger()
    i = next(i for i, e in enumerate(rows) if e["test"] and e["kind"] == kind)
    with pytest.raises(AssertionError):
        samples(rows[:i] + rows[i + 1 :])
    with pytest.raises(AssertionError):
        samples(rows[:i] + rows[i : i + 1] + rows[i:])


def test_api_substitution_or_foreign_variant_invalidates_comparison():
    rows = ledger()
    click = next(e for e in rows if e.get("operation", {}).get("method") == "click")
    click["operation"]["method"] = "post"
    with pytest.raises(AssertionError):
        samples(rows)
    click["operation"]["method"] = "click"
    click["variant_id"] = "other"
    with pytest.raises(AssertionError):
        samples(rows)
