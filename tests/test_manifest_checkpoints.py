"""Controller manifest checkpoints retain every worker byte and refresh redaction."""

import hashlib
import io
import json
from pathlib import Path

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy
from testence.evidence.writer import _worker_digest


@pytest.mark.parametrize("size", [0, 1, 262143, 262144, 262145, 524303])
def test_digest_counts_only_the_bytes_read(tmp_path, size):
    path = tmp_path / "run-gw0.jsonl"
    content = (bytes(range(256)) * (size // 256 + 1))[:size]
    path.write_bytes(content)
    assert _worker_digest(path) == (size, hashlib.sha256(content).hexdigest())


@pytest.mark.parametrize("fail", [False, True])
def test_short_worker_read_or_error_during_checkpoint(tmp_path, monkeypatch, fail):
    with EvidenceWriter(tmp_path, worker="") as controller:
        controller.emit("run.start")
        manifest = controller.run_dir / "manifest.json"
        previous = manifest.read_bytes()
        shard = controller.run_dir / "run-gw1.jsonl"
        data = '{"text":"Банкет"}\n'.encode() * 5
        shard.write_bytes(data)
        original = Path.open
        reads = []

        class ShortReader(io.BytesIO):
            def readinto(self, buffer):
                reads.append(len(buffer))
                if fail and len(reads) == 2:
                    raise OSError("worker read failed")
                return super().readinto(memoryview(buffer)[:7])

        def short_read(path, *args, **kwargs):
            if path == shard:
                return ShortReader(data)
            return original(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "open", short_read)
            if fail:
                with pytest.raises(OSError, match="worker read failed"):
                    controller.emit("run.end", run_status="passed", exit_code=0)
            else:
                controller.emit("run.end", run_status="passed", exit_code=0)
        assert len(reads) >= 2 and max(reads) <= 256 * 1024
        if fail:
            assert manifest.read_bytes() == previous
        else:
            assert json.loads(manifest.read_bytes())["ledgers"] == [
                controller.ledger_checkpoint(),
                {
                    "path": shard.name,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                },
            ]


@pytest.mark.parametrize("mutable", [False, True])
def test_each_checkpoint_masks_again_and_reads_worker_appends(tmp_path, mutable):
    keys: set[str] = set()
    policy = RedactionPolicy(keys=keys) if mutable else RedactionPolicy()  # type: ignore[arg-type]
    with (
        EvidenceWriter(tmp_path, "same", worker="", redaction_policy=policy) as controller,
        EvidenceWriter(tmp_path, "same", worker="gw0") as worker,
    ):
        worker.emit("note", text="before")
        first = worker.ledger_checkpoint()
        cases = [
            {"case_id": "meal", "variant_id": variant, "title": "sample label", "ticket": "data"}
            for variant in ("a", "b")
        ]
        collection = controller.emit("collection.end", selected=2, cases=cases)
        manifest = controller.run_dir / "manifest.json"
        initial = json.loads(manifest.read_bytes())
        assert initial["selected"] == cases and initial["ledgers"][1] == first
        collection.payload["cases"][0]["variant_id"] = "changed"
        worker.emit("note", text="after")
        controller.remember_secret("sample label")
        keys.add("ticket")
        controller.emit("run.end", run_status="passed", exit_code=0)
        final = json.loads(manifest.read_bytes())
        assert final["selected"] == [
            {**case, "title": REDACTED, "ticket": REDACTED if mutable else "data"} for case in cases
        ]
        assert final["selected_count"] == 2
        assert final["ledgers"] == [controller.ledger_checkpoint(), worker.ledger_checkpoint()]
        assert final["ledgers"][1]["bytes"] > first["bytes"]
        assert final["ledgers"][1]["sha256"] != first["sha256"]
        assert initial["selected"] == cases
