"""Private ownership starts at a disk read or the redaction boundary."""

from copy import deepcopy
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from testence import metrics
from testence.evidence.sanitize import recorded_policy, redact_events
from testence.export import LoadedRun, export_many
from tests.test_combined_comparison import bound
from tests.test_redaction_policy import _raw_run


@pytest.mark.parametrize("mode", [None, "load", "each"])
@pytest.mark.parametrize("fault", [None, "selection"])
def test_from_directory_owns_rows_and_preserves_every_attempt(tmp_path, mode, fault):
    path = bound(tmp_path, "runs", mode=mode, fault=fault)
    raw = metrics.read_raw_run(path)
    before = deepcopy(raw)
    expected = LoadedRun.from_events(raw, path)
    assert raw == before
    assert set(map(id, raw)).isdisjoint(map(id, expected.events))
    with patch.object(metrics, "read_raw_run", return_value=raw) as read:
        actual = LoadedRun.from_directory(str(path))
    read.assert_called_once_with(path)
    assert actual == expected
    start = next(event for event in raw if event["kind"] == "test.start")
    assert any(event is start for event in actual.events)
    start["nodeid"] = "local-change"
    assert actual.events != expected.events
    assert LoadedRun.from_directory(path) == expected


@pytest.mark.parametrize("mode", [None, "load", "each"])
def test_subclass_receives_raw_shards_before_normalization(tmp_path, mode):
    path = bound(tmp_path, "subclass", mode=mode)
    seen = []

    class CustomRun(LoadedRun):
        @classmethod
        def from_events(cls, events, run_dir=""):
            seen.append((deepcopy(events), run_dir))
            return super().from_events(events, run_dir)

    run = CustomRun.from_directory(str(path))
    assert seen == [(metrics.read_raw_run(path), path)]
    assert isinstance(run, CustomRun)
    assert run.events == LoadedRun.from_directory(path).events


def test_missing_directory_after_a_successful_read(tmp_path):
    path = bound(tmp_path, "missing")
    assert LoadedRun.from_directory(path).tests
    with pytest.raises(FileNotFoundError):
        LoadedRun.from_directory(path / "missing")


@pytest.mark.parametrize("names", [("only",), ("first", "middle", "last")])
@pytest.mark.parametrize("html", [False, True])
def test_export_consumers_match_the_defensive_projection(tmp_path, names, html):
    path = _raw_run(tmp_path)
    raw = metrics.load_run(path)
    policy = recorded_policy(raw)
    clean = redact_events(raw, policy)
    expected = LoadedRun.from_events(clean, path)
    expected.redaction_policy = policy
    models = []

    def capture(run, out_dir):
        models.append(run)
        return []

    # Use one read for both projections, including reader-generated damage times.
    with (
        patch.object(metrics, "load_run", return_value=raw),
        patch("testence.export.load", return_value=SimpleNamespace(export=capture)),
        # On Python 3.10 dotted patch lookup resolves the package's
        # sanitize function before it reaches the same-named submodule.
        patch.object(
            import_module("testence.evidence.sanitize"), "redact_events", return_value=clean
        ),
    ):
        export_many(path, names, tmp_path / "out", html=html)
    assert models == [expected] * len(names)
    assert expected.integrity_errors and expected.run_status == "incomplete"
    first = clean[0]
    assert any(event is first for event in models[-1].events)
    for earlier in models[:-1]:
        assert all(event is not first for event in earlier.events)
    models[-1].events[0]["changed"] = True
    assert all(model.events == expected.events for model in models[:-1])
    assert "changed" not in raw[0]
