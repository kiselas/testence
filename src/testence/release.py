"""Fail-closed validation of release decision manifests and their local evidence."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from testence.benchmark import CorpusProtocolError, validate_corpus_registry
from testence.contracts.acceptance import AcceptanceReceiptError, validate_acceptance_receipt
from testence.contracts.document import DocumentError, load_document, validate_document
from testence.contracts.versions import RELEASE_MANIFEST_SCHEMA
from testence.managed_paths import ManagedPathError, checked_member

LEGACY_RELEASE_MANIFEST_SCHEMA = "testence/release-manifest/1"

ALPHA_REQUIRED_GATES = {"G1", "G2", "G3", "G5", "G6", "G8"}
ALPHA_REQUIRED_REQUIREMENTS = {
    "R01",
    "R02",
    "R03",
    "R04",
    "R05",
    "R06",
    "R07",
    "R08",
    "R09",
    "R10",
    "R11",
    "R12",
    "R15",
    "R16",
    "R18",
    "R19",
    "R20",
    "R21",
    "R22",
    "R24",
}


class ReleaseManifestError(ValueError):
    """A release manifest is malformed, incomplete, or points at invalid evidence."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _checked_file(root: Path, reference: dict[str, Any], *, label: str) -> dict[str, Any]:
    try:
        path = checked_member(root, reference["path"])
    except ManagedPathError as exc:
        raise ReleaseManifestError(f"unsafe {label} path {reference['path']!r}: {exc}") from exc
    if not path.is_file():
        raise ReleaseManifestError(f"{label} does not exist: {reference['path']}")
    size = path.stat().st_size
    digest = _sha256(path)
    if size != reference["bytes"] or digest != reference["sha256"]:
        raise ReleaseManifestError(
            f"{label} metadata mismatch for {reference['path']}: "
            f"expected {reference['bytes']} bytes/{reference['sha256']}, "
            f"observed {size} bytes/{digest}"
        )
    return {"path": str(path), "bytes": size, "sha256": digest}


def _payload_digest(document: dict[str, Any]) -> str:
    payload = dict(document)
    payload["owner_decision"] = None
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _check_set(
    items: list[dict[str, Any]],
    *,
    prefix: str,
    count: int,
    rc_sha: str | None,
    root: Path,
    verify_files: bool,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    expected = {
        f"{prefix}{number:02d}" if prefix == "R" else f"{prefix}{number}"
        for number in range(1, count + 1)
    }
    ids = [item["id"] for item in items]
    if len(ids) != len(set(ids)) or set(ids) != expected:
        raise ReleaseManifestError(
            f"release manifest must contain every required {prefix} check exactly once"
        )
    checked_receipts: list[dict[str, Any]] = []
    for item in items:
        profiles = {receipt["profile"] for receipt in item["receipts"]}
        if item["status"] == "passed":
            if item["missing"]:
                raise ReleaseManifestError(
                    f"passed check {item['id']} must not list missing evidence"
                )
            if not item["receipts"]:
                raise ReleaseManifestError(f"passed check {item['id']} must reference evidence")
            missing_profiles = set(item["required_profiles"]) - profiles
            if missing_profiles:
                raise ReleaseManifestError(
                    f"passed check {item['id']} lacks profiles: {sorted(missing_profiles)}"
                )
            if rc_sha is None or any(
                receipt["candidate_sha"] != rc_sha for receipt in item["receipts"]
            ):
                raise ReleaseManifestError(
                    f"passed check {item['id']} is not bound to the exact RC SHA"
                )
        elif not item["missing"]:
            raise ReleaseManifestError(
                f"incomplete check {item['id']} must explain missing evidence"
            )
        if verify_files:
            for receipt in item["receipts"]:
                checked = _checked_file(root, receipt, label=f"receipt for {item['id']}")
                checked["profile"] = receipt["profile"]
                checked["candidate_sha"] = receipt["candidate_sha"]
                try:
                    validate_acceptance_receipt(
                        checked["path"],
                        expected_check=item["id"],
                        expected_profile=receipt["profile"],
                        expected_candidate_sha=receipt["candidate_sha"],
                    )
                except AcceptanceReceiptError as exc:
                    raise ReleaseManifestError(
                        f"invalid acceptance receipt for {item['id']}: {exc}"
                    ) from exc
                checked_receipts.append(checked)
    return {item["id"]: item["status"] for item in items}, checked_receipts


# Stable replay has its own scope. Do not inherit future alpha exemptions.
CORE_DEFERRED = {"R13", "R14", "R17", "R23", "G4", "G7"}
CORE_JOBS = {
    "Quality and package",
    "Documented CI template",
    "Installed wheel / browser / release artifacts",
    "Installed wheel / Windows browser",
    "Installed wheel / macOS browser",
}
for _platform in ("ubuntu-latest", "windows-latest", "macos-latest"):
    CORE_JOBS.update(
        {
            f"{_platform} / Python 3.10",
            f"{_platform} / Python 3.12",
            f"Minimum dependencies / {_platform} / Python 3.10",
            f"Visual client simulation / {_platform}",
        }
    )


def _core_receipt(
    root: Path, ref: dict[str, Any], document: dict[str, Any], check: str
) -> dict[str, Any]:
    checked = _checked_file(root, ref, label=check)
    try:
        receipt = validate_acceptance_receipt(
            checked["path"],
            expected_check=check,
            expected_profile="rc" if check == "CORE-01" else "external",
            expected_candidate_sha=document["candidate"]["rc_sha"],
        )
    except AcceptanceReceiptError as exc:
        raise ReleaseManifestError(f"invalid {check} evidence: {exc}") from exc
    subjects = [item for item in document["artifacts"] if item["path"].startswith("dist/")]
    if (
        receipt["status"] != "passed"
        or not any(item["path"].endswith(".whl") for item in subjects)
        or not any(item["path"].endswith(".tar.gz") for item in subjects)
        or receipt["subjects"] != subjects
    ):
        raise ReleaseManifestError(f"{check} requires passing evidence for the exact distributions")
    return receipt


def _check_core(
    document: dict[str, Any], required: set[str], root: Path, verify_files: bool
) -> None:
    candidate = document["candidate"]
    version = document["target_version"]
    if (
        not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
        or candidate.get("version") != version
        or candidate["tag"] != f"v{version}"
        or not document["limitations"]
    ):
        raise ReleaseManifestError("stable-core requires a matching final version, tag and scope")
    ref = document.get("core_ci")
    if (
        not ref
        or ref["profile"] != "rc"
        or not candidate["rc_sha"]
        or ref["candidate_sha"] != candidate["rc_sha"]
        or any(
            ref not in item["receipts"]
            for item in document["requirements"] + document["gates"]
            if item["id"] in required and item["status"] == "passed"
        )
    ):
        raise ReleaseManifestError("stable-core checks require the candidate's hosted CI receipt")
    if verify_files:
        receipt = _core_receipt(root, ref, document, "CORE-01")
        result = receipt["observed"]
        jobs = result.get("job_results")
        if (
            receipt["evidence_kind"] != "hosted_ci"
            or receipt["command"]["exit_code"] != 0
            or not required.issubset(receipt["check_ids"])
            or result.get("conclusion") != "success"
            or result.get("reproducible_build") is not True
            or result.get("installed_wheel_smoke") is not True
            or not isinstance(jobs, dict)
            or not CORE_JOBS.issubset(jobs)
            or any(value != "success" for value in jobs.values())
        ):
            raise ReleaseManifestError("stable-core requires the complete green hosted matrix")


def _validate_legacy(document: dict[str, Any], root: Path, *, verify_files: bool) -> dict[str, Any]:
    gates = document["gates"]
    ids = [item["id"] for item in gates]
    if len(ids) != len(set(ids)) or set(ids) != {f"G{number}" for number in range(1, 9)}:
        raise ReleaseManifestError("legacy manifest must contain each of G1-G8 exactly once")
    for gate in gates:
        if gate["status"] == "passed" and (gate["missing"] or not gate["receipts"]):
            raise ReleaseManifestError(f"legacy passed gate {gate['id']} has incomplete evidence")
        if gate["status"] != "passed" and not gate["missing"]:
            raise ReleaseManifestError(f"legacy incomplete gate {gate['id']} lacks a reason")
    if document["decision"]["status"] == "go":
        raise ReleaseManifestError("legacy release manifests cannot authorize a release")
    artifacts: list[dict[str, Any]] = []
    receipts: list[dict[str, Any]] = []
    if verify_files:
        for relative in document["artifacts"]:
            try:
                path = checked_member(root, relative)
            except ManagedPathError as exc:
                raise ReleaseManifestError(f"unsafe artifact path {relative!r}: {exc}") from exc
            if not path.is_file():
                raise ReleaseManifestError(f"release artifact does not exist: {relative}")
            artifacts.append(
                {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha256(path)}
            )
        for gate in gates:
            for relative in gate["receipts"]:
                try:
                    path = checked_member(root, relative)
                except ManagedPathError as exc:
                    raise ReleaseManifestError(f"unsafe receipt path {relative!r}: {exc}") from exc
                if not path.is_file():
                    raise ReleaseManifestError(f"release receipt does not exist: {relative}")
                receipts.append({"path": str(path), "sha256": _sha256(path)})
    return {
        "schema": LEGACY_RELEASE_MANIFEST_SCHEMA,
        "status": "no-go",
        "legacy": True,
        "ready_for_owner_decision": False,
        "gates": {item["id"]: item["status"] for item in gates},
        "artifacts": artifacts,
        "receipts": receipts,
    }


def validate_release_manifest(
    path: Path | str,
    *,
    repository_root: Path | str | None = None,
    verify_files: bool = True,
) -> dict[str, Any]:
    source = Path(path).resolve()
    root = (
        Path(repository_root).resolve(strict=True)
        if repository_root is not None
        else source.parent.parent.resolve(strict=True)
    )
    try:
        document = load_document(source)
        if not isinstance(document, dict):
            raise DocumentError("release manifest must be an object")
        schema = document.get("schema")
        filename = (
            "release-manifest-v1.schema.json"
            if schema == LEGACY_RELEASE_MANIFEST_SCHEMA
            else "release-manifest.schema.json"
        )
        validate_document(document, filename)
    except DocumentError as exc:
        raise ReleaseManifestError(str(exc)) from exc
    if document.get("schema") == LEGACY_RELEASE_MANIFEST_SCHEMA:
        return _validate_legacy(document, root, verify_files=verify_files)
    if document.get("schema") != RELEASE_MANIFEST_SCHEMA:
        raise ReleaseManifestError("unsupported release manifest schema")

    candidate = document["candidate"]
    rc_sha = candidate["rc_sha"]
    gate_statuses, gate_receipts = _check_set(
        document["gates"],
        prefix="G",
        count=8,
        rc_sha=rc_sha,
        root=root,
        verify_files=verify_files,
    )
    requirement_statuses, requirement_receipts = _check_set(
        document["requirements"],
        prefix="R",
        count=24,
        rc_sha=rc_sha,
        root=root,
        verify_files=verify_files,
    )

    artifacts: list[dict[str, Any]] = []
    if len({item["path"] for item in document["artifacts"]}) != len(document["artifacts"]):
        raise ReleaseManifestError("release artifact paths must be unique")
    if verify_files:
        artifacts = [
            _checked_file(root, item, label="release artifact") for item in document["artifacts"]
        ]
        dependency = _checked_file(
            root, document["inputs"]["dependency_inventory"], label="dependency inventory"
        )
        corpus = _checked_file(root, document["inputs"]["corpus_registry"], label="corpus registry")
        try:
            corpus_result = validate_corpus_registry(corpus["path"], repository_root=root)
        except CorpusProtocolError as exc:
            raise ReleaseManifestError(f"release corpus is invalid: {exc}") from exc
        if corpus_result["digest"] != document["inputs"]["corpus_digest"]:
            raise ReleaseManifestError("release corpus digest differs from the frozen registry")
    else:
        dependency = {}
        corpus = {}

    release_profile = document.get("release_profile", "r1")
    required_gates = ALPHA_REQUIRED_GATES if release_profile == "alpha" else set(gate_statuses)
    required_requirements = (
        ALPHA_REQUIRED_REQUIREMENTS if release_profile == "alpha" else set(requirement_statuses)
    )
    if release_profile == "stable-core":
        required_gates -= CORE_DEFERRED
        required_requirements -= CORE_DEFERRED
        _check_core(document, required_gates | required_requirements, root, verify_files)
    elif "core_ci" in document:
        raise ReleaseManifestError("core_ci belongs only to stable-core")
    if (
        release_profile == "alpha"
        and candidate["tag"]
        and not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+a[0-9]+", candidate["tag"])
    ):
        raise ReleaseManifestError("alpha cannot authorize a stable tag")
    ready = bool(
        rc_sha
        and candidate["tag"]
        and not candidate["dirty_worktree"]
        and not document["exemptions"]
        and all(gate_statuses[item] == "passed" for item in required_gates)
        and all(requirement_statuses[item] == "passed" for item in required_requirements)
    )
    if document["machine_readiness"] is not ready:
        raise ReleaseManifestError(
            f"machine_readiness must equal computed readiness ({str(ready).lower()})"
        )

    decision = document["owner_decision"]
    if decision is not None:
        expected_payload = _payload_digest(document)
        if decision["payload_digest"] != expected_payload:
            raise ReleaseManifestError("owner decision is not bound to this manifest payload")
        if verify_files:
            _checked_file(root, decision["receipt"], label="owner decision receipt")
        if decision["status"] == "go":
            if not ready:
                raise ReleaseManifestError("go requires a complete clean release candidate")
            if (
                decision["receipt"]["profile"] != "external"
                or decision["receipt"]["candidate_sha"] != rc_sha
            ):
                raise ReleaseManifestError(
                    "go owner receipt must be external and bound to the RC SHA"
                )
            if release_profile == "stable-core" and verify_files:
                approval = _core_receipt(root, decision["receipt"], document, "OWNER-01")
                review = approval["review"]
                if (
                    approval["evidence_kind"] != "external_review"
                    or review["decision"] != "accepted"
                    or review["reviewer"] != decision["owner"]
                    or review["scope_digest"] != approval["source"]["materialized_digest"]
                    or approval["expected"].get("scope") != "stable-core"
                ):
                    raise ReleaseManifestError("stable-core requires explicit owner acceptance")

    status = "go" if decision is not None and decision["status"] == "go" else "no-go"
    return {
        "schema": RELEASE_MANIFEST_SCHEMA,
        "release_profile": release_profile,
        "status": status,
        "legacy": False,
        "ready_for_owner_decision": ready,
        "payload_digest": _payload_digest(document),
        "gates": gate_statuses,
        "requirements": requirement_statuses,
        "artifacts": artifacts,
        "receipts": gate_receipts + requirement_receipts,
        "inputs": {"dependency_inventory": dependency, "corpus_registry": corpus},
    }


__all__ = [
    "LEGACY_RELEASE_MANIFEST_SCHEMA",
    "ReleaseManifestError",
    "validate_release_manifest",
]
