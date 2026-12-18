"""An invoice timing comparison must preserve the measured work."""

import pytest

from bench.outcome_scale_report import compare


def invoice(name, seconds=10):
    return dict(
        id=name,
        seconds=seconds,
        ci_ms=250,
        p50_ms=100,
        p95_ms=120,
        last_worker_ms=500,
        cases=4,
        steps=2,
        mode="healthy",
        pytest=0,
        quality=0,
        assurance={"verified": 4},
        failures={},
        writes=8,
        completed=8,
        server={"form": 4, "delete": 4, "read": 16},
        plan="plan",
        test="test",
        assertions="checks",
        fingerprints="elements",
        variants="ids",
        delays=[0, 20],
        events={
            "test.start": 4,
            "test.end": 4,
            "step.start": 64,
            "step.end": 64,
            "assertion": 40,
            "oracle": 8,
            "api.request": 20,
            "persistence.write": 8,
        },
        ops={
            "fill": [8, 11],
            "click": [8, 120],
            "expect_text": [36, 200],
            "wait_for_outcome": [8, 726],
        },
        fingerprint_cost={"role": [16, 72], "testid": [36, 150]},
    )


def test_invoice_reports_small_gains_and_reversals_with_worker_times_separate():
    report = compare(
        [(invoice("base"), invoice("new", 9.6)), (invoice("new-base"), invoice("other", 10.1))]
    )
    assert report["gains_pct"]["seconds"] == {"pairs": [4, -1], "median": 1.5}
    assert report["runs"]["base"]["with_ci_s"] == 10.25
    assert report["runs"]["base"]["fp_ms"] == 222


def test_invoice_rejects_injected_pauses_and_mixed_instrumentation():
    a, b = invoice("base"), invoice("new")
    b["timeline"] = "observe"
    with pytest.raises(ValueError, match="timeline instrumentation"):
        compare([(a, b)])
    a["timeline"] = b["timeline"] = "controls"
    with pytest.raises(ValueError, match="injected latency"):
        compare([(a, b)])


@pytest.mark.parametrize(
    "key", ["variants", "plan", "test", "assertions", "fingerprints", "delays"]
)
def test_invoice_refuses_changed_evidence(key):
    other = invoice("other")
    other[key] = "different"
    with pytest.raises(ValueError, match=key):
        compare([(invoice("base"), other)])


@pytest.mark.parametrize(
    "key", ["oracle", "persistence.write", "assertion", "step.end", "test.start"]
)
def test_invoice_refuses_shared_omissions_even_if_both_sides_agree(key):
    rows = [invoice("base"), invoice("other")]
    for row in rows:
        row["events"][key] -= 1
    with pytest.raises(ValueError, match="count"):
        compare([rows])


def test_invoice_refuses_reuse_of_a_process_or_failure_as_a_faster_result():
    with pytest.raises(ValueError, match="duplicate"):
        compare([(invoice("base"), invoice("base"))])
    fast = invoice("fast", 1)
    fast["quality"] = 10
    with pytest.raises(ValueError, match="failed"):
        compare([(invoice("base"), fast)])


@pytest.mark.parametrize("key", ["pytest", "quality", "failures"])
def test_invoice_refuses_missing_execution_or_assurance_results(key):
    row = invoice("other")
    row[key] = None
    with pytest.raises(ValueError, match="failed"):
        compare([(invoice("base"), row)])
