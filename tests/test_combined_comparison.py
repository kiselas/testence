"""A combined report must be indistinguishable from both strict comparisons."""

import json
from collections import Counter
from pathlib import Path

import pytest

from testence.cli import main
from testence.comparison import ComparisonError, compare_runs, render_comparison
from testence.evidence import events, reader
from testence.evidence.writer import EvidenceWriter
from testence.variant_comparison import compare_all, compare_variants, render_variants
from tests.test_comparison import CHECKS, attempt, replay
from tests.test_variant_comparison import run as unbound


@pytest.mark.parametrize("mode", [None, "load"])
def test_step_before_cleanup_is_context_only(tmp_path, capsys, mode):
    baseline = bound(tmp_path, "baseline", mode=mode)
    after = bound(
        tmp_path,
        "after",
        [("red", dict(omit=("record",), mutation="earlier")), ("green", dict(failed=()))],
        mode=mode,
    )
    result = compare_all(baseline, after)
    assert not result["variants"]["changes"]
    assert result["assertions"] == compare_runs(baseline, after)
    assert result["assertions"]["counts"] == {"lost_required": 1}
    (row,) = result["assertions"]["changes"]
    worker = "gw0" if mode else "controller"
    assert row["failed_steps"] == {
        "before": None,
        "after": dict(first=f"{worker}:6", last=f"{worker}:7"),
    }
    assert main(["inspect", str(after), "--compare-all", str(baseline), "--json"]) == 1
    data = capsys.readouterr().out
    assert "private" not in data and json.loads(data) == result


def test_missing_cleanup_keeps_same_first_failure_and_later_failed_step(tmp_path):
    base = dict(failed=("screen",))
    a = bound(tmp_path, "a", [("x", base)])
    b = bound(tmp_path, "b", [("x", dict(**base, omit=("keyboard",), mutation="late"))])
    result = compare_all(a, b)
    assert result["variants"]["preserved"] and result["changed"]
    assert result["assertions"]["counts"] == {"lost_required": 1}
    (row,) = result["assertions"]["changes"]
    assert "first_failure" not in row
    assert row["failed_steps"] == {
        "before": {"first": "controller:7", "last": "controller:7"},
        "after": {"first": "controller:7", "last": "controller:10"},
    }
    assert "private" not in json.dumps(result)


def bound(root, name, rows=None, *, mode=None, project="shop", fault=None):
    rows = rows or [("red", {}), ("green", dict(failed=()))]
    dist = dict(xdist_dist=mode) if mode else {}
    cases = [
        dict(
            project_id=project,
            case_id="save",
            variant_id=v,
            nodeid=opts.get("pytest_node", f"test_save[{v}]"),
        )
        for v, opts in rows
    ]

    def finish(w, failed):
        w.emit(
            "run.end",
            exit_code=int(failed),
            run_status="failed" if failed else "passed",
            collection_errors=0,
            deselected=0,
            reruns=0,
        )

    def exercise(w, index):
        meta = dict(xdist_workers=2, **dist) if mode else {}
        if fault == "selection":
            cases[0]["variant_id"] = "wrong"
        w.emit(
            "collection.end",
            cases=cases,
            selected=len(cases),
            nodeids=[c["nodeid"] for c in cases],
            errors=0,
            deselected=0,
            **meta,
        )
        failed = False
        for i, (variant, options) in enumerate(rows):
            if mode == "load" and i % 2 != index:
                continue
            opts = {"pytest_node": cases[i]["nodeid"], **options}
            failed |= attempt(w, variant, **opts)
        return failed

    with EvidenceWriter(root, name, project_id=project, worker="") as controller:
        controller.emit("run.start", **dist)
        if mode:
            failed = False
            for i in range(2):
                with EvidenceWriter(root, name, project_id=project, worker=f"gw{i}") as shard:
                    shard.emit("run.start", **dist)
                    local = exercise(shard, i)
                    finish(shard, local)
                    failed |= local
        else:
            failed = exercise(controller, 0)
        finish(controller, failed)
    return controller.run_dir


def cli(before, after):
    return ["inspect", str(after), "--compare-all", str(before)]


@pytest.mark.parametrize("side", ["baseline", "current"])
@pytest.mark.parametrize("mode,worker", [(None, "controller"), ("load", "gw1")])
@pytest.mark.parametrize(
    "end,collection,expected",
    [
        (("reruns",), (), "run.end missing fields: reruns"),
        ((), ("nodeids", "selected"), "collection.end missing fields: selected, nodeids"),
        (
            ("exit_code", "run_status"),
            ("errors",),
            "run.end missing fields: exit_code, run_status / collection.end missing fields: errors",
        ),
        (
            ("reruns", "deselected", "collection_errors"),
            ("deselected", "cases"),
            "run.end missing fields: collection_errors, deselected, reruns / collection.end missing fields: cases, deselected",
        ),
    ],
)
def test_missing_summary_fields_are_actionable_and_private(
    tmp_path, monkeypatch, capsys, side, mode, worker, end, collection, expected
):
    good = bound(tmp_path, "ok", mode=mode)
    original = events.Event.to_json

    def incomplete(event):
        line = original(event)
        if event.worker != worker or event.kind not in ("collection.end", "run.end"):
            return line
        row = json.loads(line)
        for field in end if event.kind == "run.end" else collection:
            del row[field]
        row["private-key"] = "private-value"
        return json.dumps(row, separators=(",", ":"))

    monkeypatch.setattr(events.Event, "to_json", incomplete)
    bad = bound(tmp_path, "private-folder", mode=mode)
    a, b = (bad, good) if side == "baseline" else (good, bad)
    for option in ("--compare-all", "--compare-variants"):
        assert main(["inspect", str(b), option, str(a), "--json"]) == 2
        out, err = capsys.readouterr()
        assert not out and "private" not in err
        assert f"{side}: {worker} {expected}" in err


@pytest.mark.parametrize(
    "opts,reason",
    [
        (dict(failed=("seed",)), "outcome_changed"),
        (dict(omit=("record",)), "lost_required"),
        (dict(checks={**CHECKS, "screen": "api"}), "oracle_changed"),
        (dict(expected="private-value"), "expected_changed"),
        (dict(optional=("record",)), "required_changed"),
        (dict(failed=()), "status_changed"),
    ],
)
def test_changes_even_when_variant_outcomes_match(tmp_path, capsys, opts, reason):
    old = bound(tmp_path, "a", [("x", {})])
    new = bound(tmp_path, "b", [("x", opts)])
    args = cli(old, new)
    assert main(args + ["--json"]) == 1
    text = capsys.readouterr().out
    assert "private" not in text
    data = json.loads(text)
    variants, assertions = compare_variants(old, new), compare_runs(old, new)
    assert data == dict(
        changed=True, diagnostic_only=True, variants=variants, assertions=assertions
    )
    assert assertions["counts"][reason]
    assert variants["preserved"] is (reason != "status_changed")
    assert main(args) == 1
    text = capsys.readouterr().out
    assert "private" not in text and "Review changes" in text
    assert render_variants(variants) in text and render_comparison(assertions) in text


def test_node_rename_visible_only_in_inventory(tmp_path):
    a = bound(tmp_path, "a", [("x", {})])
    b = bound(tmp_path, "b", [("x", dict(pytest_node="private-rename"))])
    report = compare_all(a, b)
    assert not report["assertions"]["changes"]
    assert report["changed"] and report["variants"]["removed"] == report["variants"]["added"] == 1
    assert "private" not in json.dumps(report)


def test_passing_addition_also_requests_review(tmp_path, capsys):
    a = bound(tmp_path, "a", [("red", {})])
    b = bound(tmp_path, "b")
    assert main(cli(a, b) + ["--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["changed"] and report["variants"]["preserved"]
    assert report["assertions"]["counts"] == dict(variant_added=1)


def test_one_physical_read_per_ledger_and_no_cached_success(tmp_path, monkeypatch, capsys):
    a = bound(tmp_path, "a")
    b = bound(tmp_path, "b", mode="load")
    reads: Counter[Path] = Counter()
    original = Path.read_bytes

    def counted(path):
        if path.suffix == ".jsonl":
            reads[path] += 1
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", counted)
    assert main(cli(a, b) + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert not data["changed"] and data["variants"]["current_outcomes"] == {
        "failed": 1,
        "passed": 1,
    }
    expected = Counter(p for root in (a, b) for p in root.glob("run*.jsonl"))
    assert reads == expected and len(expected) == 4
    with (b / "run-gw1.jsonl").open("ab") as f:
        f.write(b'{"private')
    assert main(cli(a, b) + ["--json"]) == 2
    out, err = capsys.readouterr()
    assert not out and "current" in err and "private" not in err
    assert reads == expected + expected


def test_interleaved_workers_match_independent_views(tmp_path, monkeypatch):
    # All records share a timestamp. The time merge alternates by local seq.
    monkeypatch.setattr(events, "_utc_now_iso", lambda: "2026-12-01T10:00:00.000Z")
    a = bound(tmp_path, "a", mode="load")
    b = bound(
        tmp_path, "b", [("green", dict(failed=())), ("red", dict(failed=("seed",)))], mode="load"
    )
    assert reader.read_run_ledgers(a) != reader.read_pytest_shards(a)
    report = compare_all(a, b)
    assert report["variants"] == compare_variants(a, b)
    assert report["assertions"] == compare_runs(a, b)
    first = report["assertions"]["changes"][0]["first_failure"]
    assert first["before"]["event_id"].startswith("gw0:")
    assert first["after"]["event_id"].startswith("gw1:")


def test_backward_timestamp_cannot_hide_invalid_assertion_order(tmp_path, monkeypatch):
    a = bound(tmp_path, "a")
    orig = events.Event.stamp

    def stamp(event, seq):
        orig(event, seq)
        if event.kind == "assertion":
            event.ts = "2001-01-01T00:00:00.000Z"

    monkeypatch.setattr(events.Event, "stamp", stamp)
    b = bound(tmp_path, "b")
    assert compare_variants(a, b)["preserved"]
    for fn in (compare_runs, compare_all):
        with pytest.raises(ComparisonError, match="current"):
            fn(a, b)


@pytest.mark.parametrize(
    "fault",
    ["unbound", "foreign", "direct", "selection", "each", "fake ui", "identity", "duplicate"],
)
def test_never_emit_partial_success(tmp_path, capsys, fault):
    a = bound(tmp_path, "a")
    if fault == "unbound":
        b = unbound(tmp_path, "b")
    elif fault == "foreign":
        b = bound(tmp_path, "b", project="elsewhere")
    elif fault == "direct":
        b = replay(tmp_path, "b", [("x", {})])
        assert compare_runs(a, b)["diagnostic_only"]
    elif fault == "selection":
        b = bound(tmp_path, "b", fault=fault)
    elif fault == "each":
        b = bound(tmp_path, "b", mode="each")
        assert compare_variants(b, b)["retained"] == 4
    else:
        b = bound(tmp_path, "b", [("x", dict(mutation=fault, failed=()))])
        assert compare_variants(b, b)["preserved"]
    for left, right in ((a, b), (b, a)):
        assert main(cli(left, right) + ["--json"]) == 2
        out, err = capsys.readouterr()
        assert not out and "comparison failed" in err and "private" not in err


def test_modes_are_exclusive(tmp_path):
    for other in ("--compare", "--compare-variants"):
        with pytest.raises(SystemExit) as exc:
            main(cli(tmp_path, tmp_path) + [other, str(tmp_path)])
        assert exc.value.code == 2
