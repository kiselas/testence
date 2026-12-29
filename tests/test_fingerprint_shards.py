"""An xdist worker must not publish the stale copy it read of another test."""

import json

import pytest

from testence.fingerprints import FingerprintStore


def write(store, case, value):
    store.record(case, "save", f"target-{value}", {"text": value})


def read(store, case, value):
    assert store.get(case, "save") == {"text": value}
    assert store.holds(case, "save", f"target-{value}")


@pytest.mark.parametrize("reverse", [False, True])
def test_workers_write_only_their_own_changes(tmp_path, reverse):
    path = tmp_path / "fp.json"
    serial = FingerprintStore(path, worker="")
    for case in "abc":
        write(serial, case, "old")
    serial.flush()
    workers = [FingerprintStore(path, worker=f"gw{i}") for i in range(2)]
    for case, worker in zip("ab", workers, strict=True):
        write(worker, case, "new-" + case)
    for worker in workers[::-1] if reverse else workers:
        worker.flush()
    merged = FingerprintStore(path, worker="")
    for case, worker in zip("ab", workers, strict=True):
        read(merged, case, "new-" + case)
        assert not merged.holds(case, "save", "target-old")
        assert set(json.loads(worker.write_path.read_text(encoding="utf-8"))) == {case + "::save"}
    read(merged, "c", "old")


def test_change_owner_then_partial_run_and_serial_fold(tmp_path):
    path = tmp_path / "fp.json"
    old = FingerprintStore(path, worker="gw9")
    write(old, "a", "old")
    write(old, "untouched", "keep")
    old.flush()
    current = FingerprintStore(path, worker="gw0")
    write(current, "a", "moved")
    current.flush()
    read(FingerprintStore(path, worker="gw9"), "a", "moved")
    # An unrelated update on the former owner must not refresh its stale copy.
    old = FingerprintStore(path, worker="gw9")
    write(old, "b", "later")
    old.flush()
    assert set(json.loads(old.write_path.read_text(encoding="utf-8"))) == {
        "b::save",
        "untouched::save",
    }
    current = FingerprintStore(path, worker="gw0")
    write(current, "c", "other")
    current.flush()
    current.flush()
    serial = FingerprintStore(path, worker="")
    write(serial, "d", "serial")
    serial.flush()
    assert not list(tmp_path.glob("fp.*.json"))
    merged = FingerprintStore(path, worker="")
    for case, value in {
        "a": "moved",
        "untouched": "keep",
        "b": "later",
        "c": "other",
        "d": "serial",
    }.items():
        read(merged, case, value)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert all(set(entry) == {"target", "fingerprint"} for entry in data.values())


def test_overlapping_observations_require_a_fresh_snapshot(tmp_path):
    path = tmp_path / "fp.json"
    workers = [FingerprintStore(path, worker=w) for w in ("gw0", "gw1")]
    for worker in workers:
        worker.record("a", "save", "same", {"text": worker.worker})
        worker.flush()
    for owner in ("gw0", "gw1", ""):
        store = FingerprintStore(path, worker=owner)
        assert store.get("a", "save") is None
        assert not store.holds("a", "save", "same")
        write(store, "b", owner)
        if owner:
            store.flush()
    fresh = FingerprintStore(path, worker="gw0")
    write(fresh, "a", "fresh")
    fresh.flush()
    read(FingerprintStore(path, worker=""), "a", "fresh")


def test_legacy_shard_and_rotating_secret_do_not_leak_into_other_workers(tmp_path):
    path = tmp_path / "fp.json"
    (tmp_path / "fp.gw9.json").write_text(
        json.dumps(
            {
                "a::save": {"target": "target-old", "fingerprint": {"text": "old"}},
                "b::save": {"target": "target-keep", "fingerprint": {"text": "keep"}},
            }
        ),
        encoding="utf-8",
    )
    secret = "synthetic-redact-123"
    live = []
    store = FingerprintStore(path, worker="gw0", live_secrets=lambda: tuple(live))
    read(store, "a", "old")
    write(store, "a", "new")
    live.append(secret)
    write(store, "private", secret)
    store.flush()
    raw = store.write_path.read_text(encoding="utf-8")
    assert secret not in raw and "b::save" not in raw
    merged = FingerprintStore(path, worker="")
    read(merged, "a", "new")
    read(merged, "b", "keep")
    assert not merged.holds("private", "save", json.loads(raw)["private::save"]["target"])


def test_invalid_shard_revision_cannot_hide_newer_read(tmp_path):
    path = tmp_path / "fp.json"
    (tmp_path / "fp.gw9.json").write_text(
        json.dumps(
            {
                "a::save": {
                    "target": "target-old",
                    "fingerprint": {"text": "old"},
                    "_revision": True,
                },
            }
        ),
        encoding="utf-8",
    )
    store = FingerprintStore(path, worker="gw0")
    assert not store.holds("a", "save", "target-old")
    write(store, "a", "fresh")
    store.flush()
    read(FingerprintStore(path, worker=""), "a", "fresh")


def test_failed_worker_publication_preserves_the_previous_file(tmp_path, monkeypatch):
    from testence import fingerprints

    path = tmp_path / "fp.json"
    store = FingerprintStore(path, worker="gw0")
    write(store, "a", "initial")
    store.flush()
    write(store, "a", "new")

    def fail(source, destination):
        raise OSError("synthetic write failure")

    with monkeypatch.context() as patch:
        patch.setattr(fingerprints.os, "replace", fail)
        with pytest.raises(OSError, match="synthetic write failure"):
            store.flush()
    assert list(tmp_path.iterdir()) == [store.write_path]
    read(FingerprintStore(path, worker=""), "a", "initial")
    store.flush()
    read(FingerprintStore(path, worker=""), "a", "new")


def test_serial_fold_does_not_remove_a_worker_that_started_later(tmp_path):
    path = tmp_path / "fp.json"
    serial = FingerprintStore(path, worker="")
    new = FingerprintStore(path, worker="gw1")
    write(new, "new", "live")
    new.flush()
    write(serial, "saved", "serial")
    serial.flush()
    merged = FingerprintStore(path, worker="")
    read(merged, "saved", "serial")
    read(merged, "new", "live")


def test_store_name_is_not_a_glob(tmp_path):
    path = tmp_path / "fp[1].json"
    peer = tmp_path / "fp1.gw0.json"
    peer.write_text("{}", encoding="utf-8")
    store = FingerprintStore(path, worker="gw0")
    write(store, "a", "new")
    store.flush()
    serial = FingerprintStore(path, worker="")
    read(serial, "a", "new")
    write(serial, "b", "fold")
    serial.flush()
    assert not store.write_path.exists()
    assert peer.read_text(encoding="utf-8") == "{}"
