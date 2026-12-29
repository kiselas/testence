"""An abbreviated display label cannot establish which step consumed the time."""

import json

import pytest

from testence import timing
from testence._repeated_steps import RepeatedSteps
from testence.evidence import EvidenceWriter
from testence.profiling import Profiler, render, summarize
from testence.timing_changes import ComparedSteps, changes
from testence.timing_fingerprints import FingerprintReads
from tests.test_profiling import end, start
from tests.test_timing_changes import pair


@pytest.mark.parametrize("limit", [0, 1, 5, 15, 250, 600])
@pytest.mark.parametrize("order", ["ascending", "descending", "mixed"])
def test_cutoff_keeps_first_at_equal_duration_and_never_resorts_the_input(limit, order):
    samples = [(i, i // 4) for i in range(512)]
    if order == "descending":
        samples.reverse()
    if order == "mixed":
        samples.sort(key=lambda pair: pair[0] * 37 % 512)
    expected = sorted(samples, key=lambda pair: -pair[1])[: max(1, limit)]
    profiler = Profiler(limit=limit)
    for index, ms in samples:
        profiler.feed(start(f"s{index}"))
        profiler.feed(end(f"s{index}", ms))
        assert len(profiler.steps) <= max(1, limit)
    profile = profiler.result()
    assert profile["steps"] == len(samples) and profile["unpaired_or_invalid"] == 0
    assert "id_collisions" not in profile
    assert [(s["step"], s["self_ms"]) for s in profile["slow_steps"]] == [
        (f"s{i}", ms) for i, ms in expected
    ]


@pytest.mark.parametrize(
    "left,right", [("a  b", "a b"), (" s1", "s1"), ("x" * 240 + "a", "x" * 240 + "b")]
)
@pytest.mark.parametrize("status", ["ok", "fail"])
def test_label_collision_does_not_displace_a_valid_step_or_pair_diagnostics(left, right, status):
    events = [
        start(left),
        end(right, 999, status=status, fingerprint_read_us=100),
        start("valid"),
        end("valid", 10),
        {"kind": "run.end"},
    ]
    repeat = RepeatedSteps()
    reads = FingerprintReads()
    profile = summarize(events, limit=1, repeated=repeat, fingerprints=reads)
    assert profile == summarize(events, limit=1)
    assert profile["steps"] == 1 and profile["id_collisions"] == 1
    assert profile["slow_steps"][0]["step"] == "valid"
    assert repeat.result(5)["omitted_steps"] == int(status == "ok")
    assert not reads.total.n
    assert "Conflicting step IDs" in " ".join(render(profile))
    assert "synthetic-private" not in json.dumps(profile)


def test_same_long_id_keeps_its_bounded_label():
    source = "x" * 240 + "private-suffix"
    profile = summarize([start(source), end(source, 2)])
    assert profile["slow_steps"][0]["step"] == "x" * 240
    assert "private-suffix" not in json.dumps(profile)
    assert "id_collisions" not in profile


def test_conflicting_child_invalidates_parent_and_leaves_other_workers_intact():
    profile = summarize(
        [
            start("parent"),
            start("s1", worker="gw1"),
            start("child ", 1),
            end("child", 1, 1),
            end("parent", 100, children=1),
            end("s1", 20, worker="gw1"),
        ]
    )
    assert profile["id_collisions"] == 1 and profile["unpaired_or_invalid"]
    assert [row["worker"] for row in profile["slow_steps"]] == ["gw1"]


@pytest.mark.parametrize("side", ["before", "after"])
def test_conflicting_ids_prevent_ranking_deltas_even_when_other_pairs_match(side):
    profile = summarize([start("s1"), end("s1", 10)])
    doc = {
        "profiles": dict.fromkeys(("before", "after"), profile),
        "workload": dict.fromkeys(("before", "after"), {"issues": []}),
    }
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 5)
    b.add(*pair(), 50)
    assert changes(a, b, doc, 1)["matched"] == 1
    doc["profiles"][side] = summarize([start("x y"), end("x  y", 7)])
    report = changes(a, b, doc, 1)
    assert report["withheld"] == "incomplete_or_ambiguous" and not report["rows"]


@pytest.mark.parametrize("collision", [False, True])
def test_saved_profile_keeps_valid_reads_but_marks_coverage_partial(tmp_path, collision):
    with EvidenceWriter(tmp_path, run_id="r-ranking", worker="") as writer:
        writer.emit("run.start")
        writer.emit("test.start", test="test_x.py::test_a")
        for key in ["s1", "s2"]:
            writer.emit(**start(key))
            closing = key + " " if collision and key == "s2" else key
            writer.emit(**end(closing, 3, fingerprint={"tag": "button"}, fingerprint_read_us=500))
        writer.emit("test.end", test="test_x.py::test_a", status="passed")
        writer.emit("run.end", duration_ms=10)
    data = timing.load(writer.run_dir)
    assert data["profile"].get("id_collisions", 0) == int(collision)
    assert data["fingerprint_reads"]["n"] == (1 if collision else 2)
    assert data["fingerprint_reads"]["complete"] is not collision


@pytest.mark.parametrize("bad", [True, 1, [], {}, None, "", "   "])
def test_bad_step_identity_is_not_coerced(bad):
    profile = summarize([start(bad), end(bad, 50)])
    assert profile["unpaired_or_invalid"] and not profile["slow_steps"]


@pytest.mark.parametrize(
    "bad", [{"depth": False}, {"children": False}, {"children": 0.0}, {"depth": 0.0}]
)
def test_bad_end_counts_do_not_form_a_ranked_pair(bad):
    profile = summarize([start("s1"), end("s1", 1, **bad)])
    assert profile["unpaired_or_invalid"] and not profile["slow_steps"]


def select(repeats, before, after, duration, seq):
    repeats.add(
        start("s1", operation=before),
        end("s1", duration, operation=after, seq=seq),
        duration,
    )


def test_repeated_select_keeps_value_and_label_costs_separate():
    repeats = RepeatedSteps()
    for i, (mode, ms) in enumerate([("label", 9), ("value", 2), ("value", 3), ("label", 8)], 1):
        op = {"method": "select", "by": mode}
        select(repeats, op, op, ms, i)
    data = repeats.result(5)
    assert data["groups"] == 2 and not data["omitted_steps"]
    assert [(r["sample_seq"], r["count"], r["self_ms"]) for r in data["rows"]] == [
        (1, 2, 17),
        (2, 2, 5),
    ]
    assert "synthetic-private" not in json.dumps(data)


@pytest.mark.parametrize("size", [1024, 1025])
def test_selection_mode_counts_towards_key_limit(size):
    repeats = RepeatedSteps()
    op = {"method": "select", "by": "label"}
    intent = "a" * (size - len("selectlabel"))
    for i in [1, 2]:
        repeats.add(
            start("s1", target=None, intent=intent, operation=op),
            end("s1", 1, operation=op, seq=i),
            1,
        )
    data = repeats.result(5)
    assert data["groups"] == int(size == 1024)
    assert data["omitted_steps"] == (0 if size == 1024 else 2)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"method": "fill"},
        {"method": "select", "by": "label"},
        {"method": "select", "by": "private-mode"},
        {"method": "select", "by": []},
    ],
)
@pytest.mark.parametrize("reverse", [True, False])
def test_bad_modes_do_not_fill_the_repeat_index(bad, reverse):
    repeats = RepeatedSteps(capacity=1)
    good = {"method": "select", "by": "value"}
    before, after = (bad, good) if reverse else (good, bad)
    select(repeats, before, after, 999, 1)
    select(repeats, good, good, 10, 2)
    select(repeats, good, good, 20, 3)
    data = repeats.result(1)
    assert data["omitted_steps"] == 1
    assert data["rows"][0]["sample_seq"] == 2 and data["rows"][0]["self_ms"] == 30
    assert "private-mode" not in json.dumps(data)
