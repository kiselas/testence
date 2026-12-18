"""The stable core must bind all supported platforms to one set of distributions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from testence.release import (
    CORE_JOBS,
    ReleaseManifestError,
    _payload_digest,
    validate_release_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
DEFERRED = {"R13", "R14", "R17", "R23", "G4", "G7"}


def candidate(tmp_path, monkeypatch, change=""):
    def put(name, data):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(data).encode()
        path.write_bytes(raw)
        return {"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

    def fixture(name):
        return json.loads((ROOT / "release" / name).read_bytes())

    doc = fixture("manifest-v0.1.0a4.json")
    sha = "a" * 40
    doc["candidate"].update(version="0.1.0", tag="v0.1.0", rc_sha=sha)
    doc.update(target_version="0.1.0", release_profile="stable-core")
    doc["artifacts"] = [put("dist/testence.whl", {}), put("dist/testence.tar.gz", {})]
    doc["inputs"]["dependency_inventory"] = put("inventory.json", {})
    doc["inputs"]["corpus_registry"] = put("corpus.json", {})
    monkeypatch.setattr(
        "testence.release.validate_corpus_registry",
        lambda *args, **kw: {"digest": doc["inputs"]["corpus_digest"]},
    )
    ci = fixture("evidence/v0.1.0a4/alpha-ci.json")
    owner = fixture("evidence/v0.1.0a4/owner-go.json")
    for item in (ci, owner):
        item["source"]["candidate_sha"] = sha
        item["subjects"] = doc["artifacts"]
        item["artifacts"] = []
    ci["check_ids"].append("CORE-01")
    ci["observed"]["job_results"] = {job: "success" for job in CORE_JOBS}
    owner["expected"]["scope"] = "stable-core"
    if change == "missing-job":
        del ci["observed"]["job_results"]["Minimum dependencies / macos-latest / Python 3.10"]
    if change == "skipped-job":
        ci["observed"]["job_results"]["Quality and package"] = "skipped"
    if change == "failed":
        ci["status"] = "failed"
    if change == "scope":
        owner["expected"]["scope"] = "public alpha"
    if change == "wrong-distribution":
        ci["subjects"] = doc["artifacts"][:1]
    ref = dict(put("core.json", ci), profile="rc", candidate_sha=sha)
    doc["core_ci"] = ref
    for item in doc["gates"] + doc["requirements"]:
        if item["id"] not in DEFERRED:
            item["receipts"] = [ref]
    if change == "r1":
        doc["release_profile"] = "r1"
        del doc["core_ci"]
    if change == "alpha":
        doc["release_profile"] = "alpha"
        del doc["core_ci"]
    if change == "wrong-tag":
        doc["candidate"]["tag"] = "v0.1.0rc1"
    if change == "missing-proof":
        doc.pop("core_ci")
    doc["owner_decision"]["receipt"] = dict(
        put("owner.json", owner), profile="external", candidate_sha=sha
    )
    doc["owner_decision"]["payload_digest"] = _payload_digest(doc)
    put("decision.json", doc)
    return validate_release_manifest(tmp_path / "decision.json", repository_root=tmp_path)


def test_stable_replay_leaves_broader_requirements_open(tmp_path, monkeypatch):
    result = candidate(tmp_path, monkeypatch)
    assert result["status"] == "go"
    checks = {**result["gates"], **result["requirements"]}
    assert len(checks) == 32
    assert {k for k, v in checks.items() if v != "passed"} == DEFERRED


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("missing-job", "hosted matrix"),
        ("skipped-job", "hosted matrix"),
        ("failed", "passing evidence"),
        ("scope", "explicit owner acceptance"),
        ("wrong-distribution", "exact distributions"),
        ("r1", "machine_readiness"),
        ("alpha", "alpha cannot authorize"),
        ("wrong-tag", "matching final version"),
        ("missing-proof", "hosted CI receipt"),
    ],
)
def test_stable_release_rejects_missing_or_mismatched_proof(tmp_path, monkeypatch, change, reason):
    with pytest.raises(ReleaseManifestError, match=reason):
        candidate(tmp_path, monkeypatch, change)
