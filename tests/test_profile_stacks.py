"""Step timing must survive interleaving and broken nesting without phantom owners."""

import pytest

from testence._repeated_steps import RepeatedSteps
from testence.profiling import Profiler
from testence.timing_fingerprints import FingerprintReads
from tests.test_profiling import end, start


@pytest.mark.parametrize("field", ["worker", "test", "attempt_id"])
@pytest.mark.parametrize("backwards", [True, False])
def test_same_step_names_have_independent_parent_costs(field, backwards):
    # The worker, test or attempt alone distinguishes these two live stacks.
    owners = [{field: label} for label in ("gw0", "gw1")]
    profiler = Profiler()
    for owner in owners:
        profiler.feed(start("parent", **owner))
        profiler.feed(start("child", 1, **owner))
    assert profiler.result()["unpaired_or_invalid"] == 4
    for i in [1, 0] if backwards else [0, 1]:
        profiler.feed(end("child", 10 + i, 1, **owners[i]))
    assert profiler.result()["unpaired_or_invalid"] == 2
    for i in (0, 1):
        profiler.feed(end("parent", 40 + i * 10, children=1, **owners[i]))
    result = profiler.result()
    assert result["steps"] == 4
    assert result["unpaired_or_invalid"] == 0
    assert not profiler._tops
    assert [(r["step"], r["self_ms"]) for r in result["slow_steps"]] == [
        ("parent", 39),
        ("parent", 30),
        ("child", 11),
        ("child", 10),
    ]


@pytest.mark.parametrize("depth", [0, 1, 3, 10**12])
@pytest.mark.parametrize("bad_step", [False, True])
def test_orphan_ends_do_not_retain_a_stack_per_attempt(depth, bad_step):
    profiler = Profiler()
    for i in range(512):
        profiler.feed(end("" if bad_step else "lost", 1, depth, attempt_id=str(i)))
    assert not profiler._tops
    profiler.feed(start("lost", attempt_id="1"))
    profiler.feed(end("lost", 2, attempt_id="1"))
    result = profiler.result()
    assert result["unpaired_or_invalid"] == 512
    assert result["steps"] == 1
    assert result["slow_steps"][0]["self_ms"] == 2


@pytest.mark.parametrize("depth", [1, 2, 10**12])
def test_missing_parent_does_not_inflate_open_frame_count(depth):
    profiler = Profiler()
    profiler.feed(start("orphan", depth))
    assert profiler.result()["unpaired_or_invalid"] == 1
    profiler.feed(end("orphan", 200, depth))
    assert not profiler._tops
    assert profiler.result()["unpaired_or_invalid"] == 1
    assert not profiler.result()["slow_steps"]


@pytest.mark.parametrize("levels", [1, 2, 20, 1200])
@pytest.mark.parametrize("keep_parent", [False, True])
def test_replacement_counts_each_abandoned_frame_once(levels, keep_parent):
    profiler = Profiler()
    offset = int(keep_parent)
    if keep_parent:
        profiler.feed(start("parent"))
    for i in range(levels):
        profiler.feed(start(f"s{i}", i + offset))
    assert profiler.result()["unpaired_or_invalid"] == levels + offset
    profiler.feed(start("replacement", offset))
    assert profiler.result()["unpaired_or_invalid"] == levels + offset + 1
    profiler.feed(end("replacement", 10, offset))
    if keep_parent:
        profiler.feed(end("parent", 100, children=1))
    result = profiler.result()
    assert not profiler._tops
    assert result["unpaired_or_invalid"] == levels + offset
    assert [r["step"] for r in result["slow_steps"]] == ["replacement"]


@pytest.mark.parametrize("broken", ["wrong_id", "bad_depth", "bad_timer", "collision"])
def test_damaged_child_cannot_feed_observers_or_poison_next_root(broken):
    repeats = RepeatedSteps()
    reads = FingerprintReads()
    profiler = Profiler(repeated=repeats, fingerprints=reads)
    profiler.feed(start("parent"))
    profiler.feed(start("child", 1))
    if broken == "wrong_id":
        profiler.feed(end("another", 200, 1))
        profiler.feed(end("child", -1, 1))
    elif broken == "bad_depth":
        profiler.feed(end("child", 200, False))
        profiler.feed(end("child", -1, 1))
    elif broken == "bad_timer":
        profiler.feed(end("child", -1, 1))
    else:
        profiler.feed(end("child ", 200, 1))
    profiler.feed(end("parent", 300, children=1))
    for i in (1, 2):
        profiler.feed(start(f"good{i}"))
        profiler.feed(
            end(f"good{i}", i, seq=i, fingerprint={"tag": "button"}, fingerprint_read_us=300)
        )
    result = profiler.result()
    assert not profiler._tops
    assert result["steps"] == 2
    assert result.get("id_collisions", 0) == int(broken == "collision")
    assert (
        result["unpaired_or_invalid"]
        == {"wrong_id": 3, "bad_depth": 3, "bad_timer": 2, "collision": 1}[broken]
    )
    assert reads.total.n == 2
    assert repeats.result(5)["rows"][0]["self_ms"] == 3
