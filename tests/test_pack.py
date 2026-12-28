"""Evidence-pack assembly — the failure path, which was previously verified only
by hand and by the corpus. A framework whose whole value is what it produces on
failure cannot leave that path untested.

Uses a fake engine: pack assembly must work even when the page is unreachable,
which is exactly the situation a real failure often creates.
"""

from __future__ import annotations

import hashlib
import io
import json
from collections import deque
from pathlib import Path
from typing import Any

import pytest

from testence.contracts import loads_document, validate_document
from testence.engine import NetRecord
from testence.evidence import EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy
from testence.identity import TestIdentity as Identity
from testence.identity import proof_id
from testence.triage import assemble_pack
from testence.triage import history as pack_history
from testence.triage.heal import HealProposal


class FakeEngine:
    def __init__(self, *, aria: str = '- button "Save"', broken: bool = False) -> None:
        self._aria = aria
        self._broken = broken

    def settle(self, timeout_ms: int = 1_500) -> bool:
        return True

    def aria_snapshot(self) -> str:
        if self._broken:
            raise RuntimeError("target page closed")
        return self._aria

    def network_log(self) -> list[NetRecord]:
        return [
            NetRecord("GET", "/api/v1/things", 200, 0.0, 12.0),
            NetRecord(
                "POST",
                "/api/v1/things",
                500,
                0.0,
                40.0,
                request_body='{"name":"x"}',
                response_body='{"detail":"boom"}',
            ),
        ]

    def console_log(self) -> list[dict[str, Any]]:
        return [{"level": "error", "text": "TypeError: x is not a function"}]

    def screenshot(self, path: str) -> None:
        if self._broken:
            raise RuntimeError("no page to capture")
        open(path, "wb").close()

    def browser_manifest(self) -> dict[str, Any]:
        return {"cdp_endpoint": "http://127.0.0.1:9222", "page_url": "http://app/x"}


def test_triage_opens_with_the_failure_and_ends_with_the_judge(tmp_path):
    """Stage 6, T04: TRIAGE.md opened with "You are the judge"; the person who opened
    the pack of their own failure read a prompt before the failure."""
    writer = EvidenceWriter(tmp_path, worker="")
    error = "AssertionError: total is 100.00\n" + "\n".join(f"line {n}" for n in range(20))
    pack = assemble_pack(FakeEngine(), writer, "test_thing", error=error)

    triage = (pack / "TRIAGE.md").read_text(encoding="utf-8")
    person, judge = triage.split("## For an agent judging this failure\n\n")

    assert person.startswith("# test_thing failed\n\n```text\nAssertionError: total is 100.00\n")
    assert "line 6\n... the full error is in pack.json\n```" in person
    assert "line 7" not in person
    assert "Page: http://app/x (settled)." in person
    assert "`network.jsonl`: 2 request(s) to the API, 1 failed" in person
    assert "`console.txt`: 1 error(s) in the browser console." in person
    # Only sections the pack has are offered.
    assert "screenshot.png" not in person and "heal.json" not in person
    assert judge.startswith("You are the judge for a failed browser test.")
    assert "You are the judge" not in person


def test_summary_counts_only_the_capture_written_before_screenshot(tmp_path):
    class LiveLogs(FakeEngine):
        capture_screenshots = True

        def __init__(self):
            super().__init__()
            self.network = super().network_log()
            self.console = super().console_log()
            self.reads = []

        def network_log(self):
            self.reads.append("network")
            return list(self.network)

        def console_log(self):
            self.reads.append("console")
            return list(self.console)

        def screenshot(self, path):
            super().screenshot(path)
            self.network[0].status = 503
            self.network.append(NetRecord("GET", "/api/late", 500, 0.0, 3.0))
            self.console[0]["level"] = "warning"
            self.console.append({"level": "error", "text": "late event"})
            self.console.append({"level": "error", "text": "another late event"})

    engine = LiveLogs()
    with EvidenceWriter(tmp_path, worker="") as writer:
        pack = assemble_pack(engine, writer, "test_logs", error="original failure")
    assert len(engine.network) == len(engine.console) == 3
    assert engine.reads == ["network", "console"]
    lines = (pack / "network.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["status"] for line in lines] == [200, 500]
    assert (pack / "console.txt").read_text(
        encoding="utf-8"
    ) == "[error] TypeError: x is not a function"
    triage = (pack / "TRIAGE.md").read_text(encoding="utf-8")
    assert "`network.jsonl`: 2 request(s) to the API, 1 failed" in triage
    assert "`console.txt`: 1 error(s)" in triage
    assert "original failure" in triage


def test_pack_contains_every_section_an_agent_needs(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    pack = assemble_pack(FakeEngine(), writer, "test_thing", error="AssertionError: nope")

    for name in (
        "pack.json",
        "manifest.json",
        "TRIAGE.md",
        "aria.txt",
        "network.jsonl",
        "console.txt",
        "browser.json",
        "events.json",
    ):
        assert (pack / name).exists(), f"missing {name}"

    index = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
    assert index["error"].startswith("AssertionError")
    assert index["page_settled"] is True
    assert set(index["verdicts"]) == {
        "real_bug",
        "test_bug",
        "behaviour_change",
        "ui_change",
        "flaky_timing",
        "environment",
    }
    assert index["sections_est_tokens"]["aria"] > 0
    assert index["manifest"] == "manifest.json"
    assert index["capture"]["screenshot"] == "disabled"
    assert not (pack / "screenshot.png").exists()

    # The network ledger must carry the failing response body — that is usually the
    # single most decisive piece of evidence.
    # Parsed, not matched as text: records are redacted and re-serialized, so the
    # assertion is about the evidence, not about the spacing it was written with.
    records = [
        json.loads(line)
        for line in (pack / "network.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    failed = [record for record in records if record["status"] == 500]
    assert failed and "boom" in failed[0]["resp"]
    assert "cdp_endpoint" in (pack / "browser.json").read_text(encoding="utf-8")

    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "testence/pack-manifest/2"
    for artifact in manifest["artifacts"]:
        assert "/" not in artifact["path"] and "\\" not in artifact["path"]
        content = (pack / artifact["path"]).read_bytes()
        assert artifact["bytes"] == len(content)
        assert artifact["sha256"] == hashlib.sha256(content).hexdigest()


def test_pack_survives_a_dead_page(tmp_path):
    """When the page is gone, that fact is itself evidence — assembly must not
    raise, or a crash inside triage would erase the whole failure."""
    writer = EvidenceWriter(tmp_path, worker="")
    pack = assemble_pack(FakeEngine(broken=True), writer, "test_dead", error="browser died")

    assert "unavailable" in (pack / "aria.txt").read_text(encoding="utf-8")
    assert (pack / "network.jsonl").exists()


def test_oracle_diff_is_written_when_present(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    pack = assemble_pack(
        FakeEngine(),
        writer,
        "test_oracle",
        error="oracle failed",
        oracle_diff=[{"field": "cidr", "ui": "10.0.0.0/24", "api": "10.0.1.0/24"}],
    )
    document = json.loads((pack / "oracle.json").read_text(encoding="utf-8"))
    assert document[0]["field"] == "cidr"


def test_heal_proposal_is_surfaced_in_the_index(tmp_path):
    """A triage agent must see the moved-vs-gone reading before opening sections."""
    writer = EvidenceWriter(tmp_path, worker="")
    proposal = HealProposal(
        intent="save the form",
        old_target="role='button'",
        verdict_hint="ui_change",
        score=0.91,
        new_target={"kind": "role", "value": "button", "name": "Store"},
        suggested_edit="- old\n+ new",
    )
    pack = assemble_pack(FakeEngine(), writer, "test_heal", error="not found", heal=proposal)

    index = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
    assert index["heal_hint"] == {"verdict_hint": "ui_change", "score": 0.91}
    heal = json.loads((pack / "heal.json").read_text(encoding="utf-8"))
    assert heal["new_target"]["name"] == "Store"


def test_oversized_section_is_truncated_with_a_pointer(tmp_path):
    """Budgets must clip loudly: an agent has to be able to tell "small" from
    "clipped", or it will reason about a page it only partly saw."""
    writer = EvidenceWriter(tmp_path, worker="")
    huge = '- button "x"\n' * 20_000
    pack = assemble_pack(FakeEngine(aria=huge), writer, "test_big", error="boom")

    aria = (pack / "aria.txt").read_text(encoding="utf-8")
    assert "<truncated:" in aria
    assert (pack / "full-aria.txt").exists()
    assert len(aria) < len(huge)
    assert (pack / "full-aria.txt").stat().st_size < 300_000


def test_pack_event_lands_in_the_ledger(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    assemble_pack(FakeEngine(), writer, "test_ledger", error="boom")
    events = [
        json.loads(line)
        for line in (writer.run_dir / "run.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    pack_events = [e for e in events if e["kind"] == "pack"]
    assert len(pack_events) == 1
    assert pack_events[0]["test"] == "test_ledger"
    assert "aria" in pack_events[0]["sections_est_tokens"]


def test_pack_preserves_the_completed_action_and_failed_assertion(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="gw2")
    writer.emit("step.start", test="test_toggle", step="s1", intent="Enable", target="#toggle")
    writer.emit("step.end", test="test_toggle", step="s1", status="ok")
    writer.emit(
        "assertion",
        test="test_toggle",
        assertion_id="a.on",
        claim_id="toggle.on",
        oracle_kind="ui",
        outcome="failed",
        expected={"checked": True},
        actual={"checked": False},
        source="ex.expect_visible",
    )
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="not checked")
    history = json.loads((pack / "events.json").read_text(encoding="utf-8"))
    validate_document(history, "pack-events.schema.json")
    assert history["status"] == "complete"
    events = [record["event"] for record in history["events"]]
    assert [event["kind"] for event in events] == ["step.start", "step.end", "assertion"]
    assert events[1]["status"] == "ok"
    assert events[2]["actual"] == {"checked": False}
    assert history["source"]["path"] == "run-gw2.jsonl"
    source = writer.path.read_bytes()[: history["source"]["bytes"]]
    assert history["source"]["sha256"] == hashlib.sha256(source).hexdigest()
    for record in history["events"]:
        raw = source[record["offset"] : record["offset"] + record["bytes"]]
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    artifact = next(item for item in manifest["artifacts"] if item["path"] == "events.json")
    assert artifact["sha256"] == hashlib.sha256((pack / "events.json").read_bytes()).hexdigest()


def _bind_history(writer, *, attempt="attempt-1", variant="default"):
    identity = Identity(
        project_id=writer.project_id,
        case_id="toggle",
        variant_id=variant,
        attempt_id=attempt,
        run_id=writer.run_id,
        proof_id=proof_id(writer.run_id, "toggle", variant, attempt),
        parameters={},
    )
    writer.bind_test("test_toggle", identity=identity.as_dict(), test_digest="sha256:" + "a" * 64)


def test_pack_history_isolates_attempt_variant_test_and_writer(tmp_path):
    writer = EvidenceWriter(tmp_path, run_id="isolation", worker="gw1")
    _bind_history(writer, attempt="attempt-old")
    writer.emit("step.start", test="test_toggle", step="old")
    _bind_history(writer, variant="other")
    writer.emit("step.start", test="test_toggle", step="variant")
    _bind_history(writer)
    writer.emit("step.start", test="test_other", step="other-test")
    writer.emit("step.start", test="test_toggle", step="stale-digest", test_digest="stale")
    writer.emit("step.start", test="test_toggle", step="current")
    other = EvidenceWriter(tmp_path, run_id=writer.run_id, worker="gw2")
    _bind_history(other)
    other.emit("step.start", test="test_toggle", step="other-worker")
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    history = json.loads((pack / "events.json").read_text())
    assert [record["event"]["step"] for record in history["events"]] == ["current"]
    assert history["binding"]["attempt_id"] == "attempt-1"


def test_history_reapplies_runtime_secrets_and_policy_without_copying_unrelated_fields(tmp_path):
    writer = EvidenceWriter(
        tmp_path, worker="", redaction_policy=RedactionPolicy.from_config({"keys": ["internal_id"]})
    )
    writer.emit(
        "step.start",
        test="test_toggle",
        step="s1",
        intent="Click runtime-secret-value",
        parameters={"private": "parameter-value"},
        error_trace="source-secret-value",
        risk="truth-hint-value",
        unexpected="arbitrary-payload-value",
    )
    writer.emit(
        "oracle",
        test="test_toggle",
        name="state",
        ok=False,
        actual={"password": "password-value", "internal_id": "private-id-value"},
    )
    writer.remember_secret("runtime-secret-value")
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    raw = (pack / "events.json").read_text()
    assert "<redacted>" in raw
    for secret in (
        "runtime-secret-value",
        "parameter-value",
        "source-secret-value",
        "truth-hint-value",
        "arbitrary-payload-value",
        "password-value",
        "private-id-value",
    ):
        assert secret not in raw


def test_history_retains_evidence_strength_markers(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.emit("native.used", test="test_toggle", intent="Unrecorded native interactions")
    writer.emit("network.mocked", test="test_toggle", pattern="/api/*", outcome=200)
    writer.emit("step.start", test="test_toggle", step="s1", weakenings=["fast-actionability"])
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    records = json.loads((pack / "events.json").read_text())["events"]
    assert records[0]["event"]["kind"] == "native.used"
    assert records[1]["event"]["outcome"] == 200
    assert records[2]["event"]["weakenings"] == ["fast-actionability"]


@pytest.mark.parametrize("mode", ["events", "budget", "source"])
def test_history_budgets_keep_valid_json_and_report_omissions(tmp_path, mode):
    from testence.evidence import budgets_for, estimate_tokens

    writer = EvidenceWriter(tmp_path, worker="")
    if mode == "source":
        for _ in range(100):
            writer.emit("note", text="x" * 16_000)
    count = 80 if mode == "events" else 10 if mode == "budget" else 1
    for index in range(count):
        writer.emit(
            "step.start",
            test="test_toggle",
            step=f"s{index}",
            intent="x" * 4000 if mode == "budget" else "Click",
        )
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    raw = (pack / "events.json").read_text()
    history = json.loads(raw)
    validate_document(history, "pack-events.schema.json")
    assert estimate_tokens(raw) <= budgets_for("events")
    assert history["status"] == "partial"
    triage = (pack / "TRIAGE.md").read_text(encoding="utf-8").split("## For an agent")[0]
    assert "every step" not in triage
    assert "`status`" in triage and "`omitted`" in triage
    assert history["events"][-1]["event"]["step"] == f"s{count - 1}"
    if mode == "source":
        assert history["omitted"]["source_prefix_bytes"] > 0
    else:
        assert history["omitted"]["events"] > 0


@pytest.mark.parametrize(
    "available,matched,keep",
    [
        (0, 0, 0),
        (1, 1, 0),
        (9, 9, 9),
        (16, 16, 15),
        (17, 17, 17),
        (64, 64, 64),
        (64, 64, 63),
        (64, 64, 55),
        (64, 64, 54),
        (64, 114, 15),
        (64, 114, 14),
        (64, 407, 11),
    ],
)
def test_history_keeps_exact_maximal_suffix_at_budget_boundary(
    tmp_path, monkeypatch, available, matched, keep
):
    from testence.evidence import estimate_tokens

    source = deque()
    records = []
    for i in range(matched - available, matched):
        event = {"kind": "step.start", "step": f"s{i}", "intent": 'План "Зал"\n🍽' * (1 + i % 4)}
        line = json.dumps(event).encode() + b"\n"
        source.append((i * 1000, line, event))
        records.append(
            dict(
                offset=i * 1000,
                bytes=len(line),
                sha256=hashlib.sha256(line).hexdigest(),
                event=event,
            )
        )

    def reference(n):
        result = {
            "status": "partial" if matched > n else "complete",
            "omitted": {"events": matched - n},
            "events": records[len(records) - n :],
        }
        return json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"

    expected = reference(keep)
    budget = estimate_tokens(expected)
    if keep < available:
        assert estimate_tokens(reference(keep + 1)) > budget
    monkeypatch.setattr(pack_history, "budgets_for", lambda section: budget)
    document = {"status": "complete", "omitted": {"events": 0}, "events": []}
    with EvidenceWriter(tmp_path, worker="") as writer:
        actual = pack_history._bounded_history(writer, document, source, matched)
    assert actual == expected


def test_long_history_checks_early_damage_and_only_projects_recent_matches(tmp_path, monkeypatch):
    with EvidenceWriter(tmp_path, worker="gw1") as writer:
        _bind_history(writer)
        for index in range(120):
            writer.emit("step.start", test="test_toggle", step=f"s{index}", intent="Щ" * 800)
        writer.emit("step.end", test="test_other", step="foreign", status="ok")
        raw = b'{"v":"testence/2","test":"test_toggle","kind":[]}\n' + writer.path.read_bytes()
        checkpoint = {
            "path": writer.path.name,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        monkeypatch.setattr(writer, "ledger_checkpoint", lambda: checkpoint)
        original = Path.open

        def with_damage(path, mode="r", *args, **kwargs):
            if path == writer.path and mode == "rb":
                return io.BytesIO(raw)
            return original(path, mode, *args, **kwargs)

        projected = []
        sanitize = writer.sanitized

        def count_projection(value, **kwargs):
            if isinstance(value, dict) and value.get("kind") == "step.start":
                projected.append(value["step"])
            return sanitize(value, **kwargs)

        monkeypatch.setattr(Path, "open", with_damage)
        monkeypatch.setattr(writer, "sanitized", count_projection)
        pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="original failure")
    doc = loads_document((pack / "events.json").read_bytes())
    validate_document(doc, "pack-events.schema.json")
    assert doc["status"] == "partial" and doc["omitted"]["invalid_records"] == 1
    n = len(doc["events"])
    assert 0 < n < 16
    assert doc["omitted"]["events"] == 120 - n
    assert [r["event"]["step"] for r in doc["events"]] == [f"s{i}" for i in range(120 - n, 120)]
    assert projected == [f"s{i}" for i in range(119, 103, -1)]
    for record in doc["events"]:
        line = raw[record["offset"] : record["offset"] + record["bytes"]]
        assert hashlib.sha256(line).hexdigest() == record["sha256"]


@pytest.mark.parametrize("damage", ["missing", "shortened", "changed", "corrupt-record"])
def test_history_source_damage_never_erases_the_failure_pack(tmp_path, monkeypatch, damage):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.emit("step.start", test="test_toggle", step="s1")
    raw = writer.path.read_bytes()
    if damage == "corrupt-record":
        raw += b"not-json\n"
        monkeypatch.setattr(
            writer,
            "ledger_checkpoint",
            lambda: {
                "path": writer.path.name,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            },
        )
    original = Path.open

    def damaged_read(path, mode="r", *args, **kwargs):
        if path == writer.path and mode == "rb":
            if damage == "missing":
                raise FileNotFoundError(path)
            if damage == "shortened":
                return io.BytesIO(b"")
            if damage == "changed":
                return io.BytesIO(raw.replace(b"s1", b"s2"))
            return io.BytesIO(raw)
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", damaged_read)
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    history = json.loads((pack / "events.json").read_text())
    assert (pack / "aria.txt").exists()
    validate_document(history, "pack-events.schema.json")
    if damage == "corrupt-record":
        assert history["status"] == "partial"
        assert history["omitted"]["invalid_records"] == 1
        assert len(history["events"]) == 1
    else:
        assert history["status"] == "unavailable"
        assert history["events"] == []


def test_history_checkpoint_excludes_later_appends(tmp_path, monkeypatch):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.emit("step.start", test="test_toggle", step="before")
    original = writer.ledger_checkpoint

    def checkpoint_then_append():
        checkpoint = original()
        writer.emit("step.end", test="test_toggle", step="after", status="ok")
        return checkpoint

    monkeypatch.setattr(writer, "ledger_checkpoint", checkpoint_then_append)
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    records = json.loads((pack / "events.json").read_text())["events"]
    assert [record["event"]["step"] for record in records] == ["before"]


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_history_keeps_strict_json_when_custom_oracle_records_nonfinite_numbers(tmp_path, value):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.emit("step.start", test="test_toggle", step="s1")
    writer.emit("oracle", test="test_toggle", name="custom", actual=value)
    pack = assemble_pack(FakeEngine(), writer, "test_toggle", error="failure")
    history = loads_document((pack / "events.json").read_bytes())
    assert history["status"] == "partial"
    assert history["omitted"]["invalid_records"] == 1
    assert len(history["events"]) == 1


def test_pack_carries_the_plan_claims_and_failed_oracle(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.bind_test(
        "test_create",
        plan={
            "schema": "testence/planspec/2",
            "project_id": "feature",
            "id": "feature.create",
            "path": "specs/create.md",
        },
        claims=["feature.create.persisted"],
        plan_digest="sha256:" + "a" * 64,
        test_digest="sha256:" + "b" * 64,
        policy_digest="sha256:" + "c" * 64,
    )
    writer.emit(
        "oracle",
        test="test_create",
        name="persistence",
        ok=False,
        diff=[{"field": "id", "ui": "42", "api": "<missing>"}],
    )
    pack = assemble_pack(
        FakeEngine(),
        writer,
        "test_create",
        error="oracle failed",
        oracle_diff=writer.last_oracle_diff("test_create"),
    )

    index = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
    assert index["test"] == "test_create"
    assert index["plan"]["id"] == "feature.create"
    assert index["claims"] == ["feature.create.persisted"]
    assert index["verdict_template"] == "verdict.template.json"
    template = json.loads((pack / "verdict.template.json").read_text(encoding="utf-8"))
    assert template["plan_id"] == "feature.create"
    assert template["plan_digest"] == "sha256:" + "a" * 64
    assert template["pack_digest"].startswith("sha256:")
    assert template["claim_results"][0]["claim_id"] == "feature.create.persisted"
    assert json.loads((pack / "oracle.json").read_text(encoding="utf-8"))[0]["field"] == "id"
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    assert "verdict.template.json" not in {artifact["path"] for artifact in manifest["artifacts"]}
