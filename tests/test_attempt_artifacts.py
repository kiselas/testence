"""An artifact belongs to its attempt even when pytest names and file labels collide."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from testence.triage import assemble_pack
from tests.test_pack import FakeEngine, _bind_history


@pytest.mark.parametrize("reference", ["both", "pack", "test.end"])
def test_archived_shared_packs_are_unavailable_even_to_the_last_attempt(tmp_path, reference):
    with EvidenceWriter(tmp_path, run_id="shared", worker="") as writer:
        writer.emit("run.start")
        for i, folder in enumerate(("common/pack", r"common\pack", "own/pack"), 1):
            _bind_history(writer, variant=f"order-{i}")
            writer.emit("test.start", test="test_toggle")
            if reference != "test.end":
                writer.emit("pack", test="test_toggle", dir=folder, error=f"failure {i}")
            fields = {"pack": folder} if reference != "pack" else {}
            writer.emit("test.end", test="test_toggle", status="failed", **fields)
        writer.emit("run.end", run_status="failed")
    for folder in ("common", "own"):
        root = writer.run_dir / folder / "pack"
        root.mkdir(parents=True)
        (root / "aria.txt").write_text(folder, encoding="utf-8")
    raw = [json.loads(line) for line in writer.path.read_bytes().splitlines()]
    original = json.dumps(raw)
    normalized = reconcile_events(raw)
    assert json.dumps(raw) == original
    for events in (normalized, reconcile_events(normalized)):
        assert events[-1]["run_status"] == "incomplete"
        assert [i["code"] for i in events[-1]["integrity_errors"]] == ["shared_pack"]
        # A pack-only writer still emits a test.end without a path. Account
        # for both attempt ends separately from the rows owning a reference.
        affected = [e for e in events if e.get("variant_id") in ("order-1", "order-2")]
        assert [e["variant_id"] for e in affected if e["kind"] == "test.end"] == [
            "order-1",
            "order-2",
        ]
        if reference == "pack":
            assert all("pack" not in e for e in affected if e["kind"] == "test.end")
        kinds = {"pack", "test.end"} if reference == "both" else {reference}
        rows = [e for e in affected if e["kind"] in kinds]
        assert {(e["variant_id"], e["kind"]) for e in rows} == {
            (variant, kind) for variant in ("order-1", "order-2") for kind in kinds
        }
        assert len(rows) == (4 if reference == "both" else 2)
        assert all(
            e["pack_unavailable"] == "shared_pack" and "dir" not in e and "pack" not in e
            for e in rows
        )
    run = LoadedRun.from_directory(writer.run_dir)
    assert [test.status for test in run.tests] == ["failed"] * 3
    assert [run.attachment_bytes(test, "aria.txt") for test in run.tests] == [None, None, b"own"]


@pytest.mark.parametrize("unbind", [False, True])
def test_retry_keeps_both_complete_packs_and_their_own_files(tmp_path, unbind):
    test = "test_toggle"
    with EvidenceWriter(tmp_path, run_id="retry", project_id="orders", worker="") as writer:
        writer.emit("run.start")
        for i in (1, 2):
            _bind_history(writer, attempt=f"attempt-{i}")
            writer.emit("test.start", test=test, nodeid=test)
            folder = writer.test_dir(test)
            assert writer.test_dir(test) == folder
            visual = folder / "pack"
            visual.mkdir()
            (visual / f"visual-{i}.json").write_text("{}", encoding="utf-8")
            writer.attach(test, "receipt.txt", f"order {i}")
            writer.emit("step.start", test=test, step=f"s{i}", intent=f"open {i}")
            writer.emit("step.end", test=test, step=f"s{i}", status="failed")
            pack = assemble_pack(FakeEngine(aria=f"menu {i}"), writer, test, error=f"failure {i}")
            assert pack == visual
            writer.emit(
                "test.end",
                test=test,
                nodeid=test,
                status="failed",
                rerun=i == 1,
                retries=i - 1,
                pack=pack.relative_to(writer.run_dir).as_posix(),
            )
            if unbind:
                writer.unbind_test(test)
        writer.emit("run.end", run_status="failed")
    run = LoadedRun.from_directory(writer.run_dir)
    run.attachments = "full"
    assert not run.integrity_errors
    (final,) = run.tests
    (first,) = final.reruns
    assert first.pack_dir != final.pack_dir
    assert len(list(writer.run_dir.glob("*/pack/pack.json"))) == 2
    for i, attempt in enumerate((first, final), 1):
        path = run.pack_path(attempt, "pack.json")
        assert path is not None
        index = json.loads(path.read_bytes())
        assert index["proof_id"] == attempt.proof_id
        assert index["error"] == f"failure {i}"
        assert index["visual_comparisons"] == [f"visual-{i}.json"]
        assert run.attachment_bytes(attempt, "aria.txt") == f"menu {i}".encode()
        assert [data for _, data in run.own_attachments(attempt)] == [f"order {i}".encode()]
        manifest = json.loads((path.parent / "manifest.json").read_bytes())
        assert manifest["proof_id"] == attempt.proof_id
        for item in manifest["artifacts"]:
            raw = (path.parent / item["path"]).read_bytes()
            assert len(raw) == item["bytes"]
            assert hashlib.sha256(raw).hexdigest() == item["sha256"]


@pytest.mark.parametrize(
    "pair",
    [
        ("x" * 80 + "[first]", "x" * 80 + "[second]"),
        ("test.py::case[a/b]", "test.py::case[a?b]"),
        ("test.py::case[synthetic-one]", "test.py::case[synthetic-two]"),
    ],
)
def test_distinct_labels_with_the_same_safe_name(tmp_path, pair):
    with EvidenceWriter(
        tmp_path, worker="", redact_values=["synthetic-one", "synthetic-two"]
    ) as writer:
        folders = []
        for i, name in enumerate(pair):
            alias = name + "@group"
            writer.bind_test(
                name, pytest_nodeid=alias, identity={"case_id": "order", "variant_id": str(i)}
            )
            folder = writer.test_dir(alias)
            assert writer.test_dir(name) == folder
            assert folder.parent == writer.run_dir and len(folder.name) <= 80
            assert "synthetic-" not in folder.name
            folders.append(folder)
        assert not folders[0].samefile(folders[1])
        assert writer.test_dir(pair[0]) == folders[0]


def test_simultaneous_workers_never_claim_the_same_directory(tmp_path):
    barrier = Barrier(4)

    def save(i):
        with EvidenceWriter(tmp_path, run_id="parallel", worker=f"gw{i}") as writer:
            _bind_history(writer, attempt=f"attempt-gw{i}-1")
            barrier.wait(timeout=15)
            return assemble_pack(FakeEngine(), writer, "test_toggle", error=f"worker {i}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        packs = list(pool.map(save, range(4)))
    assert len(set(packs)) == 4
    for i, path in enumerate(packs):
        index = json.loads((path / "pack.json").read_bytes())
        assert index["attempt_id"] == f"attempt-gw{i}-1"
        assert index["error"] == f"worker {i}"


def test_shared_pack_on_other_worker_is_diagnosed_without_a_second_test_end():
    rows = [
        {"kind": "pack", "test": "same", "dir": "shared/pack", "worker": worker}
        for worker in ("gw0", "gw1")
    ]
    events = reconcile_events([*rows, {"kind": "run.end", "run_status": "passed"}])
    assert events[-1]["run_status"] == "incomplete"
    assert events[-1]["integrity_errors"][0]["code"] == "shared_pack"
    assert all("dir" not in row for row in events if row["kind"] == "pack")


def test_standalone_boundaries_and_new_sessions_do_not_reclaim_an_existing_path(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    folders = []
    for _ in range(2):
        with EvidenceWriter(Path("runs"), run_id="same", worker="gw0") as writer:
            for _ in range(2):
                writer.emit("test.start", test="same")
                folder = writer.test_dir("same")
                assert not folder.is_absolute()
                (folder / "final.png").write_bytes(bytes([len(folders)]))
                folders.append(folder)
                writer.emit("test.end", test="same", status="passed")
    assert len(set(folders)) == 4
    assert [(p / "final.png").read_bytes() for p in folders] == [bytes([i]) for i in range(4)]


def test_new_secret_invalidates_a_previously_readable_directory_name(tmp_path):
    with EvidenceWriter(tmp_path, worker="") as writer:
        name = "test_menu[synthetic-value]"
        first = writer.test_dir(name)
        writer.remember_secret("synthetic-value")
        second = writer.test_dir(name)
        assert first != second and "synthetic-value" not in second.name
        assert writer.test_dir(name) == second


@pytest.mark.parametrize(
    "name", ["", ".", "..", "aux.log", "CON", "manifest.json", "run-gw1.jsonl"]
)
def test_claim_is_a_child_and_does_not_consume_run_metadata(tmp_path, name):
    with EvidenceWriter(tmp_path, worker="") as writer:
        path = writer.test_dir(name)
        assert path.resolve().parent == writer.run_dir.resolve()
        assert path.is_dir() and path.name != name
        writer.emit("run.start")
        assert (writer.run_dir / "manifest.json").is_file()


def test_attachment_numbering_survives_gaps_and_concurrent_same_label_writes(tmp_path, monkeypatch):
    with EvidenceWriter(tmp_path, worker="gw0") as writer:

        def save(i):
            entry = writer.attach("orders", "same.txt", f"item {i}")
            return writer.run_dir / entry["path"]

        first, second = save(1), save(2)
        occupied = second.with_name("003-" + second.name[4:])
        occupied.write_bytes(b"existing")
        first.unlink()
        original = Path.iterdir

        def no_scan(path):
            if path == second.parent:
                raise AssertionError("attachment numbering should not enumerate the directory")
            return original(path)

        monkeypatch.setattr(Path, "iterdir", no_scan)
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = [second, *pool.map(save, range(3, 19))]
        assert len(set(paths)) == len(paths)
        assert occupied.read_bytes() == b"existing"
        assert [path.read_text(encoding="utf-8") for path in paths] == [
            f"item {i}" for i in range(2, 19)
        ]
