"""An HTTP call next to a comparison is not proof of persistence."""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import jsonschema
import pytest

from testence.assurance import evaluate_attempt
from testence.ci import evaluate_ci
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.persistence import (
    PersistenceTracker,
    ReadGuard,
    Rule,
    _read_digest,
    persistence_rules,
)
from testence.ui_policy import ui_plan_errors

ROOT = Path(__file__).resolve().parents[1]


def _run(directory, group):
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "bench/persistence_proof.py"),
            "--group",
            group,
            "--out",
            str(directory),
        ],
        cwd=ROOT,
        timeout=300,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads((directory / "result.json").read_text())


@pytest.fixture(scope="module")
def successful(tmp_path_factory):
    directory = tmp_path_factory.mktemp("proof") / "valid"
    data = _run(directory, "valid")
    assert data["pytest"] == data["quality"] == 0
    assert data["attempts"] == 4
    return directory, load_run(directory / "runs" / data["id"])


def _attempt_header(events):
    # These synthetic extracts contain only the selected attempts, without
    # the complete xdist inventories of the original four-worker run.
    source = next(e for e in events if e["kind"] == "run.start")
    return {key: value for key, value in source.items() if key != "xdist_dist"}


def test_incomplete_worker_projection_cannot_claim_full_coverage(successful):
    root, events = successful
    header = next(e for e in events if e["kind"] == "run.start")
    assert header["xdist_dist"] == "load"
    run = LoadedRun.from_events([header, *_events(events)])
    assert any(
        "inconsistent shared xdist collections" in e
        for e in ui_plan_errors(run, load_plan(root / "plan.json"))
    )


def _events(events, variant="reference"):
    return [deepcopy(e) for e in events if str(e.get("test", "")).endswith(f"[{variant}]")]


def test_green_shortcuts_fail_assurance_with_and_without_external_review(tmp_path):
    folder = tmp_path / "gaps"
    report = _run(folder, "gaps")
    assert report["pytest"] == 0 and report["quality"] == 10
    assert len(report["results"]) == 15 and set(report["results"].values()) == {"unverified"}
    ci = evaluate_ci(run_dir=folder / "runs" / report["id"], run_id=report["id"], test_exit=0)
    assert ci["quality"]["mode"] == "assurance" and ci["final_exit"] == 10
    assert any("unverified persistence a.stored" in e for e in ci["quality"]["errors"])
    assert report["reads"]["client-repair"] == report["writes"]["client-repair"] == 2
    details = json.loads((folder / "ci.json").read_text())["quality"]["errors"]
    for errors in (details, ci["quality"]["errors"]):
        assert any("[client-repair]" in e and "between click and fresh read" in e for e in errors)
    for variant in report["results"]:
        assert any(
            f"[{variant}]" in error and "unverified persistence" in error for error in details
        )


@pytest.mark.parametrize("kind", ["step.start", "step.end"])
@pytest.mark.parametrize("bad", [False, ["fast-actionability"]])
def test_fresh_read_requires_a_strict_click(successful, kind, bad):
    rows = _events(successful[1])
    write = next(e for e in rows if e["kind"] == "persistence.write")
    edge = next(e for e in rows if e["kind"] == kind and e.get("step") == write["step"])
    edge["weakenings"] = bad
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert (
        "unverified persistence a.stored: missing approved browser click"
        in result["assurance_reasons"]
    )


def test_one_api_event_or_two_even_when_polling(successful):
    _, events = successful
    for name in ("reference", "helper", "delayed", "stable"):
        rows = _events(events, name)
        attempt = next(e for e in rows if e["kind"] == "test.end")
        assert attempt["assurance"] == "verified"
        calls = [e for e in rows if e["kind"] == "api.request"]
        writes = [e for e in rows if e["kind"] == "persistence.write"]
        assert len(writes) == 1 and len(calls) == (2 if name in {"delayed", "stable"} else 1)
        link = next(e for e in rows if e.get("assertion_id") == "a.stored")["persistence"]
        assert link["read_id"] == calls[-1]["event_id"]
        assert link["write_id"] == writes[0]["event_id"]
        assert all(e["write_id"] == link["write_id"] for e in calls)
        assert link["calls"] == calls[-1].get("attempts", 1)
        if len(calls) == 2:
            assert link["calls"] >= 3
            assert link["first_read_id"] == calls[0]["event_id"]
        else:
            assert "first_read_id" not in link and "first_read_digest" not in link


@pytest.mark.parametrize("variant", ["stable", "delayed"])
@pytest.mark.parametrize(
    "damage", ["entity", "method", "attempts", "response", "body", "event_id", "partial"]
)
def test_preserved_first_poll_is_checked_on_replay(successful, variant, damage):
    root, events = successful
    rows = _events(events, variant)
    header = _attempt_header(events)
    first, last = [e for e in rows if e["kind"] == "api.request"]
    assert last["attempts"] >= 3 and first["response"]["body"]["stored"] == (variant == "stable")
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    if damage == "entity":
        first["url"] += "-other"
    elif damage == "method":
        first["method"] = "HEAD"
    elif damage == "attempts":
        first["attempts"] = 2
    elif damage == "response":
        first.pop("response")
    elif damage == "body":
        first["response"]["body"] = {"stored": "replaced"}
    elif damage == "event_id":
        first["event_id"] = "gw0:9999"
    else:
        for e in rows:
            if "persistence" in e:
                e["persistence"].pop("first_read_digest", None)
    result = evaluate_attempt(rows, rows[-1])
    run = LoadedRun.from_events([header, *rows])
    errors = ui_plan_errors(run, load_plan(root / "plan.json"))
    assert result["assurance"] == run.tests[0].assurance == "unverified"
    assert result["observed_required_assertions"] == 1
    for reasons in (errors, result["assurance_reasons"]):
        assert any("a.stored" in r and "first fresh read" in r for r in reasons)


@pytest.mark.parametrize("variant", ["reference", "helper", "delayed", "stable"])
@pytest.mark.parametrize(
    "damage",
    [
        "missing-flags",
        "false-flags",
        "invalid-flags",
        "closing-flag",
        "closing-null",
        "closing-false",
        "missing-count",
        "false-count",
        "float-count",
        "positive-count",
        "nested",
        "empty-end",
    ],
)
def test_save_requires_one_strict_leaf_click(successful, variant, damage):
    root, events = successful
    rows = _events(events, variant)
    header = _attempt_header(events)
    write = next(e for e in rows if e["kind"] == "persistence.write")
    start, end = [
        e for e in rows if e["kind"] in ("step.start", "step.end") and e["step"] == write["step"]
    ]
    if damage == "missing-flags":
        del start["weakenings"]
    elif damage == "false-flags":
        start["weakenings"] = False
    elif damage == "invalid-flags":
        start["weakenings"] = True
    elif damage == "closing-flag":
        end["weakenings"] = ["fast-actionability"]
    elif damage == "closing-null":
        end["weakenings"] = None
    elif damage == "closing-false":
        end["weakenings"] = False
    elif damage == "missing-count":
        del end["children"]
    elif damage == "false-count":
        end["children"] = False
    elif damage == "float-count":
        end["children"] = 0.0
    elif damage == "positive-count":
        end["children"] = 1
    elif damage == "nested":
        pos = rows.index(end)
        rows[pos:pos] = [
            dict(edge, step="s999", target="other", operation={}, depth=1, event_id=f"nested:{i}")
            for i, edge in enumerate((start, end))
        ]
    else:
        end["weakenings"] = []
    result = evaluate_attempt(rows, rows[-1])
    run = LoadedRun.from_events([header, *rows])
    errors = ui_plan_errors(run, load_plan(root / "plan.json"))
    assert run.tests[0].status == "passed" and result["required_assertions"] == 2
    if damage == "empty-end":
        assert result["assurance"] == run.tests[0].assurance == "verified"
        assert not errors and result["observed_required_assertions"] == 2
        return
    assert result["assurance"] == run.tests[0].assurance == "unverified"
    assert result["observed_required_assertions"] == 1
    for reasons in (errors, result["assurance_reasons"]):
        assert any("a.stored" in r and "missing approved browser click" in r for r in reasons)
    assert any("a.visible: missing ordered UI action click" in e for e in errors)
    if damage == "closing-flag":
        assert result["weakenings"] == ["fast-actionability"]


@pytest.mark.parametrize(
    "damage",
    [
        "missing-flags",
        "weak",
        "missing-count",
        "boolean",
        "float",
        "child",
        "before",
        "after",
        "wrapper",
    ],
)
def test_result_is_a_strict_leaf_inside_optional_groups(successful, damage):
    root, events = successful
    rows = _events(events)
    header = _attempt_header(events)
    check = next(e for e in rows if e.get("assertion_id") == "a.visible")
    start, end = [
        e for e in rows if e.get("step") == check["step"] and e["kind"].startswith("step.")
    ]
    if damage == "missing-flags":
        del start["weakenings"]
    elif damage == "weak":
        end["weakenings"] = ["fast-actionability"]
    elif damage == "missing-count":
        del end["children"]
    elif damage in ("boolean", "float", "child"):
        end["children"] = {"boolean": False, "float": 0.0, "child": 1}[damage]
    elif damage == "wrapper":
        for edge in (start, end):
            edge["depth"] += 1
        opened = dict(start, step="s99", depth=0, event_id="wrapper:1")
        closed = dict(end, step="s99", depth=0, children=1, event_id="wrapper:2")
        for edge in (opened, closed):
            edge.pop("operation")
        rows.insert(rows.index(start), opened)
        rows.insert(rows.index(end) + 1, closed)
    else:
        # Keep the declared count at zero, even when a nested step is recorded.
        at = rows.index(check) + int(damage == "after")
        rows[at:at] = [
            dict(e, step="s99", depth=1, event_id=f"extra:{i}")
            for i, e in enumerate(rows)
            if (e.get("operation") or {}).get("method") == "click"
        ]
    state = evaluate_attempt(rows, rows[-1])
    run = LoadedRun.from_events([header, *rows])
    errors = ui_plan_errors(run, load_plan(root / "plan.json"))
    assert run.tests[0].status == "passed" and state["required_assertions"] == 2
    if damage == "wrapper":
        assert state["assurance"] == run.tests[0].assurance == "verified"
        assert not errors and state["observed_required_assertions"] == 2
    else:
        assert state["assurance"] == run.tests[0].assurance == "unverified"
        # a.stored also needs the approved visible result of this specific Save.
        assert state["observed_required_assertions"] == 0
        assert any("a.stored" in e and "missing visible result after click" in e for e in errors)
        reason = {
            "before": "nested step inside UI check",
            "after": "nested step inside UI check",
            "weak": "non-strict UI check",
            "missing-flags": "missing UI actionability flags",
        }.get(damage, "invalid child count for UI check")
        for messages in (errors, state["assurance_reasons"]):
            assert any("a.visible" in e and reason in e for e in messages)


def test_legacy_poll_checks_first_request_without_requiring_new_fields(successful):
    root, events = successful
    rows = _events(events, "delayed")
    header = _attempt_header(events)
    plan = load_plan(root / "plan.json")
    first, last = [e for e in rows if e["kind"] == "api.request"]
    assert first["response"]["body"] != last["response"]["body"]
    for e in rows:
        if "persistence" in e:
            link = e["persistence"]
            assert link.pop("first_read_id") == first["event_id"]
            assert len(link.pop("first_read_digest")) == 64
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    assert not ui_plan_errors(LoadedRun.from_events([header, *rows]), plan)
    first.pop("response")
    first.pop("status")
    first["error"] = "TimeoutError: synthetic first read"
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    first["url"] += "-other"
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "unverified"
    assert any(
        "first fresh read" in r
        for r in ui_plan_errors(LoadedRun.from_events([header, *rows]), plan)
    )


@pytest.mark.parametrize("variant", ["delayed", "stable"])
@pytest.mark.parametrize(
    "damage", ["write", "other-url", "folded", "no-result", "both", "bad-status", "no-body"]
)
def test_a_matching_final_get_cannot_cover_a_broken_first_poll(successful, variant, damage):
    _, events = successful
    rows = _events(events, variant)
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    first, last = [e for e in rows if e["kind"] == "api.request"]
    assert first["write_id"] == last["write_id"]
    if damage == "write":
        first["method"] = "POST"
    elif damage == "other-url":
        first["url"] += "/other"
    elif damage == "folded":
        first["attempts"] = 2
    elif damage == "no-result":
        del first["status"], first["response"]
    elif damage == "both":
        first["error"] = "unavailable"
    elif damage == "bad-status":
        first["status"] = 200.0
    elif damage == "no-body":
        del first["response"]["body"]
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert (
        "unverified persistence a.stored: missing or changed first fresh read"
        in result["assurance_reasons"]
    )


@pytest.mark.parametrize("fault", ["timeout", "unavailable"])
def test_a_later_fresh_read_can_resolve_a_transient_error(successful, fault):
    _, events = successful
    rows = _events(events, "delayed")
    first, last = [e for e in rows if e["kind"] == "api.request"]
    assert first["url"] == last["url"]
    if fault == "timeout":
        del first["status"], first["response"]
        first["error"] = "TimeoutError: initial read"
    else:
        first["status"] = 503
    # Replacing a recorded response is never a genuine transient fault.
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "unverified"
    _bind_first_read(rows, first)
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"


def _bind_first_read(rows, first):
    # Model both receipts written at the time of the synthetic fault.
    for event in rows:
        if "persistence" in event:
            assert event["persistence"]["first_read_id"] == first["event_id"]
            event["persistence"]["first_read_digest"] = _read_digest(first)


@pytest.mark.parametrize("damage", ["single-count", "no-url", "no-body", "bad-status", "no-status"])
def test_a_matching_digest_does_not_make_a_malformed_single_read_valid(successful, damage):
    _, events = successful
    rows = _events(events)
    (read,) = [e for e in rows if e["kind"] == "api.request"]
    if damage == "single-count":
        read["attempts"] = 1
    elif damage == "no-url":
        del read["url"]
    elif damage == "no-body":
        del read["response"]["body"]
    elif damage == "bad-status":
        read["status"] = True
    elif damage == "no-status":
        del read["status"]
    for event in rows:
        if event["kind"] in {"oracle", "assertion"} and "persistence" in event:
            event["persistence"]["read_digest"] = _read_digest(read)
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert any("unverified persistence a.stored" in r for r in result["assurance_reasons"])


@pytest.mark.parametrize(
    "damage",
    [
        "two",
        "too-many",
        "bool",
        "short",
        "over-total",
        "nonfinite",
        "no-span",
        "no-detail",
        "no-link",
        "different-window",
        "no-expected-window",
        "lost-first",
    ],
)
def test_stable_save_needs_the_final_matching_sequence(successful, damage):
    _, events = successful
    rows = _events(events, "stable")
    oracle = next(e for e in rows if e["kind"] == "oracle")
    assertion = next(e for e in rows if e.get("assertion_id") == "a.stored")
    detail = oracle["observation"]
    assert detail["stable_reads"] == detail["attempts"] >= 3
    assert detail["stable_ms"] >= 180
    assert oracle["persistence"]["stability_ms"] == assertion["persistence"]["stability_ms"] == 180
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    if damage == "two":
        detail["stable_reads"] = 2
    elif damage == "too-many":
        detail["stable_reads"] = detail["attempts"] + 1
    elif damage == "bool":
        detail["stable_reads"] = True
    elif damage == "short":
        detail["stable_ms"] = 179.99
    elif damage == "over-total":
        detail["stable_ms"] = detail["elapsed_ms"] + 1
    elif damage == "nonfinite":
        detail["stable_ms"] = float("nan")
    elif damage == "no-span":
        del detail["stable_ms"]
    elif damage == "no-detail":
        del detail["stable_reads"], detail["stable_ms"]
    elif damage == "lost-first":
        first = next(e for e in rows if e["kind"] == "api.request")
        del first["response"], first["status"]
        first["error"] = "timeout"
        _bind_first_read(rows, first)
    else:
        for event in (oracle, assertion):
            if damage == "no-link":
                del event["persistence"]["stability_ms"]
            elif damage == "different-window":
                event["persistence"]["stability_ms"] = 1
            elif damage == "no-expected-window":
                del event["expected"]["stability_ms"]
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert (
        "unverified persistence a.stored: inconsistent stability window"
        in result["assurance_reasons"]
    )


@pytest.mark.parametrize(
    "damage", ["none", "short", "two", "first-error", "missing", "bool", "negative"]
)
def test_legacy_window_still_needs_sufficient_time_and_reads(successful, damage):
    _, events = successful
    rows = _events(events, "stable")
    oracle = next(e for e in rows if e["kind"] == "oracle")
    assertion = next(e for e in rows if e.get("assertion_id") == "a.stored")
    detail = oracle["observation"]
    del detail["stable_reads"], detail["stable_ms"]
    first, last = [e for e in rows if e["kind"] == "api.request"]
    if damage in {"two", "first-error"}:
        last["attempts"] = detail["attempts"] = 2 if damage == "two" else 3
    if damage == "first-error":
        del first["response"], first["status"]
        first["error"] = "timeout"
        _bind_first_read(rows, first)
    elif damage == "short":
        detail["elapsed_ms"] = 179.9
    elif damage == "missing":
        del detail["elapsed_ms"]
    for event in (oracle, assertion):
        link = event["persistence"]
        del link["stability_ms"]
        link["calls"] = last["attempts"]
        link["read_digest"] = _read_digest(last)
        if damage in {"bool", "negative"}:
            event["expected"]["stability_ms"] = True if damage == "bool" else -1
    result = evaluate_attempt(rows, rows[-1])
    if damage == "none":
        assert result["assurance"] == "verified"
    else:
        assert result["assurance"] == "unverified"
        assert (
            "unverified persistence a.stored: inconsistent stability window"
            in result["assurance_reasons"]
        )


def test_legacy_single_read_cannot_prove_a_window_even_with_a_long_elapsed_time(successful):
    _, events = successful
    rows = _events(events)
    for event in rows:
        if event["kind"] == "oracle":
            event["observation"]["elapsed_ms"] = 500
            event["expected"]["stability_ms"] = 180
        elif event.get("assertion_id") == "a.stored":
            event["expected"]["stability_ms"] = 180
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "unverified"
    assert (
        "unverified persistence a.stored: inconsistent stability window"
        in result["assurance_reasons"]
    )


def test_declared_events_match_public_schema(successful):
    _, events = successful
    schema = ROOT / "src/testence/contracts/schemas/evidence.schema.json"
    validator = jsonschema.Draft202012Validator(json.loads(schema.read_text()))
    for row in _events(events) + _events(events, "delayed"):
        validator.validate(row)
        link = row.get("persistence", {})
        if "first_read_id" in link:
            for field in ("first_read_id", "first_read_digest"):
                partial = dict(link)
                del partial[field]
                assert not validator.is_valid({**row, "persistence": partial})
            assert not validator.is_valid({**row, "persistence": dict(link, calls=1)})
        if row["kind"] == "persistence.write":
            assert not validator.is_valid({**row, "status": 503})
        if row["kind"] == "oracle":
            assert not validator.is_valid({**row, "persistence": {}})


@pytest.mark.parametrize(
    ("variant", "before", "method", "allowed"),
    [
        ("reference", "click", "POST", True),
        ("reference", "write", "GET", True),
        ("reference", "write", "HEAD", True),
        ("reference", "write", "OPTIONS", True),
        ("reference", "write", "DELETE", False),
        ("reference", "write", "post", False),
        ("reference", "write", None, False),
        ("reference", "write", [], False),
        ("reference", "last", "PUT", False),
        ("stable", "last", "PATCH", False),
        ("helper", "last", "POST", False),
        ("helper", "visible", "POST", False),
        ("reference", "other-attempt", "POST", False),
        ("reference", "oracle", "POST", True),
    ],
)
def test_client_request_window(successful, variant, before, method, allowed):
    root, events = successful
    rows = _events(events, variant)
    write = next(e for e in rows if e["kind"] == "persistence.write")
    click = next(e for e in rows if e["kind"] == "step.start" and e["step"] == write["step"])
    last = next(e for e in reversed(rows) if e["kind"] == "api.request")
    oracle = next(e for e in rows if e["kind"] == "oracle")
    visible = next(
        e for e in rows if e["kind"] == "step.start" and e.get("target") == "testid='message'"
    )
    boundary = {
        "click": click,
        "write": write,
        "last": last,
        "oracle": oracle,
        "visible": visible,
        "other-attempt": write,
    }[before]
    request = {**last, "event_id": "gw0:9999", "url": "/other"}
    for key in ("write_id", "attempts", "method"):
        request.pop(key, None)
    if method is not None:
        request["method"] = method
    if before == "other-attempt":
        request["attempt_id"] = "mismatched"
    rows.insert(rows.index(boundary), request)
    run_events = list(events)
    run_events.insert(events.index(boundary), request)
    result = evaluate_attempt(rows, rows[-1])
    errors = ui_plan_errors(LoadedRun.from_events(run_events), load_plan(root / "plan.json"))
    if allowed:
        assert result["assurance"] == "verified"
        assert not errors
    else:
        assert result["assurance"] == "unverified"
        assert result["observed_required_assertions"] == 1
        for reasons in (errors, result["assurance_reasons"]):
            message = (
                "between click and visible result"
                if before == "visible"
                else "between click and fresh read"
            )
            assert any("a.stored" in r and message in r for r in reasons)


def _two_saves(events):
    reference = _events(events)
    second = _events(events, "stable")
    for e in second:
        e["worker"] = reference[0]["worker"]
    header = _attempt_header(events)
    return header, reference, second


@pytest.mark.parametrize("position", ["before-click", "after-click", "before-read", "after-read"])
def test_closed_callback_only_disproves_an_overlapping_save(successful, position):
    root, events = successful
    header, reference, second = _two_saves(events)
    prior = next(e for e in reference if e["kind"] == "test.start")
    late = dict(prior, kind="api.request", method="POST", event_id="callback:1", url="/repair")
    click = next(
        i
        for i, e in enumerate(second)
        if e["kind"] == "step.start" and e.get("operation", {}).get("method") == "click"
    )
    read = max(i for i, e in enumerate(second) if e["kind"] == "api.request")
    index = {
        "before-click": click,
        "after-click": click + 1,
        "before-read": read,
        "after-read": read + 1,
    }[position]
    run = LoadedRun.from_events([header, *reference, *second])
    run.events.insert(1 + len(reference) + index, late)
    damaged = deepcopy(run.events)
    errors = ui_plan_errors(run, load_plan(root / "plan.json"))
    assert "save: test API write without a matching active worker attempt" in errors
    assert not any("[reference]" in error for error in errors)
    assert any(
        "[stable] / a.stored:" in error and "between click and fresh read" in error
        for error in errors
    ) == (position in {"after-click", "before-read"})
    assert run.events == damaged


@pytest.mark.parametrize("damage", ["proof_id", "attempt_id", "test", "absent", "transfer"])
def test_client_write_stays_with_active_save(successful, damage):
    root, events = successful
    plan = load_plan(root / "plan.json")
    header, reference, second = _two_saves(events)
    start = next(e for e in second if e["kind"] == "test.start")
    request = {
        **start,
        "kind": "api.request",
        "method": "POST",
        "event_id": "fault:1",
        "url": "/repair",
    }
    if damage == "transfer":
        prior = next(e for e in reference if e["kind"] == "test.start")
        for key in (
            "test",
            "nodeid",
            "case_id",
            "variant_id",
            "attempt_id",
            "proof_id",
            "parameters",
        ):
            request[key] = prior[key]
    elif damage == "absent":
        for key in ("test", "nodeid", "case_id", "variant_id", "attempt_id", "proof_id"):
            request.pop(key)
    else:
        request[damage] = "unrelated"
    saved = deepcopy(request)
    rows = [header, *reference, *second]
    pos = next(
        i
        for i, e in enumerate(rows)
        if e["kind"] == "persistence.write" and e["proof_id"] == start["proof_id"]
    )
    # The independent review must also detect a change after the report was built.
    existing = LoadedRun.from_events(rows)
    assert not ui_plan_errors(existing, plan)
    existing.events.insert(pos, request)
    rows.insert(pos, request)
    run = LoadedRun.from_events(rows)
    for loaded in (existing, run):
        errors = ui_plan_errors(loaded, plan)
        assert any(
            "[stable]" in reason
            and "a.stored" in reason
            and "between click and fresh read" in reason
            for reason in errors
        )
        assert not any("[reference]" in reason for reason in errors)
    assert len(run.tests) == 2
    first, last = run.tests
    assert (first.status, first.assurance) == ("passed", "verified")
    assert (last.status, last.assurance) == ("passed", "unverified")
    assert any("unverified persistence a.stored" in reason for reason in last.assurance_reasons)
    assert sum(step.step == "api.request" for step in first.steps) == 1
    assert sum(step.step == "api.request" for step in last.steps) == 3
    assert request == saved
    assert next(e for e in run.events if e.get("event_id") == "fault:1") == saved


@pytest.mark.parametrize(
    "key", ["attempt", "proof_id", "case_id", "plan_digest", "test_digest", "policy_digest"]
)
def test_foreign_read_cannot_supply_ui_evidence(successful, key):
    root, events = successful
    rows = deepcopy(events)
    read = next(e for e in rows if e["kind"] == "api.request" and e["test"].endswith("[reference]"))
    if key == "attempt":
        read[key] = 2
    else:
        del read[key]
    run = LoadedRun.from_events(rows)
    assert len(run.tests) == 4
    (reference,) = [t for t in run.tests if t.nodeid.endswith("[reference]")]
    assert reference.status == "passed" and reference.assurance == "unverified"
    assert all(t.assurance == "verified" for t in run.tests if t is not reference)
    message = "test API request belongs to a different attempt"
    assert message in reference.assurance_reasons
    assert any(
        "[reference]" in e and message in e
        for e in ui_plan_errors(run, load_plan(root / "plan.json"))
    )


@pytest.mark.parametrize("kind", ["write", "read"])
def test_worker_field_cannot_move_client_call_to_another_active_save(successful, kind):
    root, events = successful
    plan = load_plan(root / "plan.json")
    header = _attempt_header(events)
    reference = _events(events)
    second = _events(events, "stable")
    other = reference[0]["worker"]
    assert other != second[0]["worker"]
    start = next(e for e in second if e["kind"] == "test.start")
    left = next(i for i, e in enumerate(reference) if e["kind"] == "test.start") + 1
    pos = next(i for i, e in enumerate(second) if e["kind"] == "persistence.write")
    if kind == "write":
        request = {
            **start,
            "seq": 9999,
            "event_id": f"{start['worker']}:9999",
            "kind": "api.request",
            "method": "POST",
            "url": "/repair",
        }
        second.insert(pos, request)
    else:
        request = next(e for e in second if e["kind"] == "api.request")
        assert request["event_id"] == f"{start['worker']}:{request['seq']}"
    rows = [header, *reference[:left], *second, *reference[left:]]
    before = LoadedRun.from_events(rows)
    before_ref = next(t for t in before.tests if t.nodeid.endswith("[reference]"))
    assert before_ref.assurance == "verified"
    index = rows.index(request)
    changed = dict(request, worker=other)
    rows[index] = changed
    saved = deepcopy(changed)
    run = LoadedRun.from_events(rows)
    assert len(run.tests) == 2
    assert next(t for t in run.tests if t.nodeid.endswith("[reference]")) == before_ref
    stable = next(t for t in run.tests if t.nodeid.endswith("[stable]"))
    message = "test API request belongs to a different attempt"
    assert stable.status == "passed" and stable.assurance == "unverified"
    assert message in stable.assurance_reasons
    assert sum(step.step == "api.request" for step in stable.steps) == (3 if kind == "write" else 2)
    existing = next(
        e
        for e in before.events
        if e.get("event_id") == request["event_id"] and e.get("proof_id") == start["proof_id"]
    )
    existing["worker"] = other
    for loaded in before, run:
        errors = ui_plan_errors(loaded, plan)
        assert any("[stable]" in reason and message in reason for reason in errors)
        assert not any("[reference]" in reason for reason in errors)
        if kind == "write":
            assert any("a.stored" in r and "between click and fresh read" in r for r in errors)
    assert changed == saved


@pytest.mark.parametrize("damage", ["event_id", "proof_id", "attempt_id", "seq", "malformed"])
def test_foreign_request_metadata_alone_does_not_override_active_worker(successful, damage):
    from testence.evidence.reconcile import RequestOwners

    _, events = successful
    starts = [e for e in events if e["kind"] == "test.start"]
    owner = RequestOwners().owner
    first, other = starts[:2]
    assert first["worker"] != other["worker"]
    owner(first)
    owner(other)
    request = {
        **first,
        "kind": "api.request",
        "event_id": f"{other['worker']}:123",
        "seq": 123,
        "proof_id": other["proof_id"],
        "attempt_id": other["attempt_id"],
    }
    if damage == "event_id":
        request["event_id"] = f"{first['worker']}:123"
    elif damage == "malformed":
        request["event_id"] = []
    elif damage == "seq":
        request["seq"] = 124
    else:
        request[damage] = first[damage]
    assert owner(request) is first


def test_client_writes_are_isolated_by_worker_and_attempt(successful):
    root, events = successful
    header, reference, second = _two_saves(events)
    for e in second:
        e["worker"] = "other"
    start = next(e for e in reference if e["kind"] == "test.start")
    setup = {
        **start,
        "kind": "api.request",
        "method": "POST",
        "event_id": "setup:1",
        "url": "/setup",
    }
    service = {"kind": "api.request", "worker": start["worker"], "method": "POST", "url": "/setup"}
    # Both attempts are open. Only the second worker has clicked so far.
    pos = next(i for i, e in enumerate(second) if e["kind"] == "persistence.write")
    left = reference.index(start) + 1
    rows = [
        header,
        service,
        *reference[:left],
        *second[:pos],
        setup,
        *second[pos:],
        *reference[left:],
    ]
    run = LoadedRun.from_events(rows)
    assert len(run.tests) == 2
    assert all(t.assurance == "verified" for t in run.tests)
    assert not ui_plan_errors(run, load_plan(root / "plan.json"))


def test_interleaved_diagnostic_does_not_change_explicit_links(successful):
    _, events = successful
    rows = _events(events)
    at = next(i for i, e in enumerate(rows) if e.get("assertion_id") == "a.stored")
    rows.insert(at, {**rows[at], "kind": "note", "event_id": "gw0:9999"})
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"


@pytest.mark.parametrize(
    "damage",
    [
        "missing-read",
        "missing-write",
        "changed-body",
        "changed-path",
        "other-attempt",
        "other-worker",
        "missing-worker",
        "reused-id",
        "swapped-order",
        "not-get",
        "fake-click",
        "other-action",
        "oracle-changed",
        "oracle-failed",
        "oracle-numeric-ok",
        "oracle-missing-ok",
        "oracle-kind",
        "oracle-bool-calls",
        "oracle-float-calls",
        "oracle-numeric-actual",
        "oracle-numeric-expected",
        "oracle-missing-null",
        "oracle-null-expected",
        "another-plan",
        "duplicate-id",
        "missing-link",
        "fake-status",
        "mismatched-read",
        "late-assertion",
        "duplicate-oracle",
    ],
)
def test_broken_persistence_chain_is_never_proof(successful, damage):
    _, all_events = successful
    events = _events(all_events)
    end = next(e for e in events if e["kind"] == "test.end")
    assert evaluate_attempt(events, end)["assurance"] == "verified"
    read = next(e for e in events if e["kind"] == "api.request")
    write = next(e for e in events if e["kind"] == "persistence.write")
    oracle = next(e for e in events if e["kind"] == "oracle")
    observation = next(e for e in events if e.get("assertion_id") == "a.stored")
    if damage == "missing-read":
        events.remove(read)
    elif damage == "missing-write":
        events.remove(write)
    elif damage == "changed-body":
        read["response"]["body"] = {"stored": False}
    elif damage == "changed-path":
        read["url"] += "/another"
    elif damage == "other-attempt":
        read["attempt_id"] = "different"
    elif damage == "missing-worker":
        del write["worker"]
    elif damage == "other-worker":
        write["worker"] = "different"
    elif damage == "reused-id":
        observation["persistence"]["read_id"] = write["event_id"]
    elif damage == "swapped-order":
        events.remove(read)
        events.insert(events.index(write), read)
    elif damage == "not-get":
        read["method"] = "POST"
    elif damage == "fake-click":
        next(e for e in events if e["kind"] == "step.end" and e.get("step") == write["step"])[
            "operation"
        ]["dispatch"] = "not_called"
    elif damage == "other-action":
        write["step"] = "s1"
    elif damage == "oracle-changed":
        oracle["actual"] = {"stored": False}
    elif damage == "oracle-failed":
        oracle["ok"] = False
    elif damage == "oracle-numeric-ok":
        oracle["ok"] = 1
    elif damage == "oracle-missing-ok":
        del oracle["ok"]
    elif damage == "oracle-kind":
        oracle["oracle_kind"] = "ui"
    elif damage == "oracle-bool-calls":
        oracle["persistence"]["calls"] = True
    elif damage == "oracle-float-calls":
        oracle["persistence"]["calls"] = 1.0
    elif damage == "oracle-numeric-actual":
        oracle["actual"]["stored"] = 1
    elif damage == "oracle-numeric-expected":
        oracle["expected"]["fields"]["stored"] = 1
    elif damage == "oracle-missing-null":
        observation["actual"] = None
        del oracle["actual"]
    elif damage == "oracle-null-expected":
        observation["expected"] = oracle["expected"] = None
    elif damage == "another-plan":
        write["rule_digest"] = "0" * 64
    elif damage == "duplicate-id":
        events.insert(events.index(read), deepcopy(read))
    elif damage == "missing-link":
        del observation["persistence"]
    elif damage == "fake-status":
        write["status"] = 503
    elif damage == "mismatched-read":
        read["write_id"] = "unrelated"
    elif damage == "late-assertion":
        events.remove(observation)
        events.append(observation)
    elif damage == "duplicate-oracle":
        events.insert(events.index(oracle), {**oracle, "event_id": "gw0:9999"})
    result = evaluate_attempt(events, end)
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert any("unverified persistence a.stored" in r for r in result["assurance_reasons"])


def test_reviewed_plan_requires_the_declaration_even_if_removed_from_evidence(successful):
    root, events = successful
    plan = load_plan(root / "plan.json")
    changed = deepcopy(events)
    for event in changed:
        if event["kind"] == "test.start":
            for row in event["assertions"]:
                row.pop("persistence", None)
    errors = ui_plan_errors(LoadedRun.from_events(changed), plan)
    assert len([e for e in errors if "missing or changed persistence rule" in e]) == 4


@pytest.mark.parametrize(
    "change",
    [
        {"ui": "unknown"},
        {"method": "GET"},
        {"read": "/state/{elsewhere}"},
        {"read": "//other/{variant}"},
        {"read": "/../state/{variant}"},
        {"write": "/path?x={variant}"},
        {"optional": True},
        {"read": "/state/{variant.__class__}"},
    ],
)
def test_invalid_rules_fail_before_execution(successful, change):
    root, _ = successful
    doc = json.loads((root / "plan.json").read_text())
    doc["x-testence-persistence"]["a.stored"].update(change)
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


def test_parameter_must_be_a_safe_segment_and_never_appears_in_declaration(successful):
    root, _ = successful
    plan = load_plan(root / "plan.json")
    for value in (None, False, "", ".", "..", "a/b", "a%2fb", "x?y", "x#y"):
        with pytest.raises(ContractError):
            persistence_rules(plan, {"variant": value})
    rule = persistence_rules(plan, {"variant": "synthetic-private-id"})["a.stored"]
    assert rule.read == "/api/state/synthetic-private-id"
    assert "synthetic-private-id" not in json.dumps(rule.declaration())


def test_unapproved_origin_cannot_supply_a_fresh_read():
    guard = ReadGuard("http://127.0.0.1:1234/state/7", "controller:1")
    guard.capture({"method": "GET", "url": "http://127.0.0.1:4321/state/7"}, None)
    assert "origin" in guard.evidence()["error"]


@pytest.mark.parametrize("outcome", ["finished", "duplicate", "mocked", "timeout", "late"])
def test_wait_only_for_the_original_pending_write(outcome):
    base = "http://127.0.0.1:1234"
    rule = Rule("a.visible", "button", "POST", "/save", "/state", "a" * 64)
    tracker = PersistenceTracker({"a.stored": rule}, base)
    record = SimpleNamespace(
        method="POST", url=base + "/save", mocked=outcome == "mocked", failure=None, status=None
    )
    log = [record]
    engine, writer = Mock(spec=["network_log", "wait_for_response"]), Mock()
    engine.network_log.return_value = log
    tracker.clicked("s1", "button", 0, 0 if outcome == "late" else 1, engine=engine)

    def finish(path, *, method, since, timeout_ms, predicate):
        assert (path, method, since, timeout_ms) == ("/save", "POST", 0, 123)
        assert predicate(record) and not predicate(deepcopy(record))
        if outcome != "timeout":
            record.status = 201
        if outcome == "duplicate":
            log.append(deepcopy(record))
        # A successful adapter returns the exact captured record.
        return record if record.status is not None else None

    engine.wait_for_response.side_effect = finish
    guard = tracker.begin("a.stored", engine, writer, "test", pending_ms=123)
    assert guard is not None
    assert engine.wait_for_response.call_count == int(outcome not in {"mocked", "late"})
    assert writer.emit.call_count == int(outcome == "finished")
    assert bool(guard.error) == (outcome != "finished")
