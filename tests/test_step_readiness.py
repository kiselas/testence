import json
from types import SimpleNamespace

import pytest

from bench.step_readiness import Save, summarize_saves, validate_saves

MS = 1_000_000


def test_save_visibility_depends_only_on_elapsed_time(monkeypatch):
    save = Save(50, "old", False, accepted=10 * MS)
    lost = Save(50, "old", True, accepted=10 * MS)
    for t, value in [(10, "old"), (30, "old"), (59, "old"), (60, "new"), (101, "new")]:
        monkeypatch.setattr("bench.step_readiness.time.monotonic_ns", lambda: t * MS)
        assert save.read("new") == value
        assert lost.read("new") == "old"
    assert save.reads == lost.reads == [t * MS for t in (10, 30, 59, 60, 101)]


@pytest.mark.parametrize(
    ("visible", "reads", "confirmed", "overlap", "gap", "lag"),
    [
        (20, [23, 125], 129, 20, 75, 79),
        (70, [71], 77, 50, 0, 27),
        (45, [50], 54, 45, 0, 4),
    ],
)
def test_polling_gap_excludes_ui_and_return_path(
    tmp_path, visible, reads, confirmed, overlap, gap, lag
):
    save = Save(50, None, False, accepted=0, reads=[t * MS for t in reads])
    args = SimpleNamespace(cases=1, mode="healthy", out=tmp_path)
    (tmp_path / "marks-0.json").write_text(json.dumps([visible * MS, confirmed * MS]))
    samples = validate_saves(args, {("0", 1): save}, {0: [len(reads)]}, 1)
    summary = summarize_saves(samples)
    assert summary["first_read_hits"] == int(len(reads) == 1)
    assert summary["ms"]["overlap_ms"]["sum"] == overlap
    assert summary["ms"]["polling_gap_ms"]["sum"] == gap
    assert summary["ms"]["ready_to_confirm_ms"]["sum"] == lag


@pytest.mark.parametrize(
    ("reads", "attempts"),
    [
        ([20], 1),  # accepted before ready
        ([20, 60], 1),  # missing call
        ([15, 60], 2),  # before visible result
        ([20, 80], 2),  # after confirmation
        ([55, 60], 2),  # unnecessary repeat after success
    ],
)
def test_inconsistent_read_timeline_is_rejected(tmp_path, reads, attempts):
    save = Save(50, None, False, accepted=0, reads=[t * MS for t in reads])
    args = SimpleNamespace(cases=1, mode="healthy", out=tmp_path)
    (tmp_path / "marks-0.json").write_text(json.dumps([18 * MS, 70 * MS]))
    with pytest.raises(AssertionError):
        validate_saves(args, {("0", 1): save}, {0: [attempts]}, 1)


def test_lost_first_write_has_no_latency_sample(tmp_path):
    save = Save(0, None, True, accepted=0, reads=[20 * MS, 120 * MS])
    args = SimpleNamespace(cases=1, mode="lost", out=tmp_path)
    (tmp_path / "marks-0.json").write_text(json.dumps([18 * MS]))
    samples = validate_saves(args, {("0", 1): save}, {0: [2]}, 1)
    assert not samples
    assert summarize_saves(samples)["ms"] == {}
