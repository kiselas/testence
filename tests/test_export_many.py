"""An export request owns one ledger view and isolated consumer data."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.cli import main
from testence.evidence import LedgerIntegrityError
from testence.export import ExporterError, export_many, export_run
from testence.report import render_report
from tests.test_export import _FakeEntry, build_ledger
from tests.test_redaction_policy import _raw_run

FORMATS = ("allure", "ctrf", "junit")


def _files(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("policy", ["full", "minimal", "none", "raw"])
@pytest.mark.parametrize("html", [False, True])
def test_batch_matches_individual_exports_and_returns_every_file(tmp_path, policy, html):
    run = build_ledger(tmp_path)
    separate = tmp_path / "separate"
    for name in FORMATS:
        export_run(run, name, separate / f"{name}-results", attachments=policy)
    if html:
        render_report(run, separate / "report.html")
    batch = tmp_path / "batch"
    files = export_many(run, FORMATS, batch, attachments=policy, html=html)
    expected = _files(separate)
    assert expected and _files(batch) == expected
    assert {file.relative_to(batch) for file in files} == expected.keys()


def test_single_read_and_mask_per_request_and_no_reuse_across_requests(tmp_path, monkeypatch):
    run = build_ledger(tmp_path)
    ledger = run / "run.jsonl"
    counts = {"read": 0, "redact": 0}
    read_bytes = Path.read_bytes
    module = importlib.import_module("testence.evidence.sanitize")
    reconciliation = importlib.import_module("testence.evidence.reconcile")
    reconcile = reconciliation._reconcile
    cleaned = []
    checked = []
    redact = module.redact_events

    def track_read(self):
        if self == ledger:
            counts["read"] += 1
        return read_bytes(self)

    def track_mask(*args, **kwargs):
        counts["redact"] += 1
        result = redact(*args, **kwargs)
        cleaned.append(result)
        return result

    def track_checked(events, **kwargs):
        if cleaned and events is cleaned[0]:
            assert kwargs["copy_events"] is False
            checked.append(events)
        return reconcile(events, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", track_read)
    monkeypatch.setattr(module, "redact_events", track_mask)
    monkeypatch.setattr(reconciliation, "_reconcile", track_checked)
    export_many(run, FORMATS, tmp_path / "one", html=True)
    assert counts == {"read": 1, "redact": 1}
    assert len(checked) == 1
    with ledger.open("ab") as stream:
        stream.write(b"broken record\n")
    with pytest.raises(LedgerIntegrityError):
        export_many(run, FORMATS, tmp_path / "two", html=True)
    assert counts == {"read": 2, "redact": 1}
    assert not (tmp_path / "two").exists()


def test_plugins_can_keep_and_modify_their_own_models(tmp_path, monkeypatch):
    root = build_ledger(tmp_path)
    retained = []

    def modify(run, out_dir):
        retained.append(run)
        run.fingerprint["os"] = "modified"
        login = next(row for row in run.events if row["kind"] == "test.start")
        login["markers"].append("modified")
        login["requirements"][0]["id"] = "modified"
        run.tests.clear()
        run.attachments = "raw"
        return []

    def keep(run, out_dir):
        retained.append(run)
        return []

    plugins = {
        name: _FakeEntry(name, SimpleNamespace(name=name, export=fn))
        for name, fn in (("change", modify), ("observe", keep), ("last", keep))
    }
    monkeypatch.setattr("testence.export._discovered", lambda: plugins)
    assert export_many(root, tuple(plugins), attachments="none") == []
    first, second, last = retained
    assert first.tests == []
    for model in (second, last):
        assert len(model.tests) == 2 and model.attachments == "none"
        assert model.fingerprint["os"] == "test"
        event = next(row for row in model.events if row["kind"] == "test.start")
        assert event["markers"] == ["Login", "Smoke"]
        assert event["requirements"][0]["id"] == "REQ-LOGIN"
    last.events.clear()
    last.fingerprint.clear()
    assert second.events and second.fingerprint["os"] == "test"


def test_html_and_plugins_receive_only_redacted_data_and_keep_damage(tmp_path, monkeypatch):
    root = _raw_run(tmp_path)
    original = (root / "run.jsonl").read_bytes()
    marker = b"legacy-clear-authtoken-77"
    assert marker in original
    observed = []

    def record(run, out_dir):
        observed.append(run)
        return []

    entry = _FakeEntry("observe", SimpleNamespace(name="observe", export=record))
    monkeypatch.setattr("testence.export._discovered", lambda: {"observe": entry})
    out = tmp_path / "out"
    files = export_many(root, ("observe", *FORMATS), out, html=True)
    assert (out / "report.html") in files
    assert all(marker not in path.read_bytes() for path in files)
    (model,) = observed
    assert model.run_status == "incomplete" and model.integrity_errors
    assert marker.decode() not in repr(model.events)
    assert (root / "run.jsonl").read_bytes() == original


@pytest.mark.parametrize(
    "names",
    [
        [],
        "ctrf",
        ["ctrf", "CTRF"],
        ["ctrf", "ctrf"],
        ["ctrf", "unknown-batch-format"],
        ["../other"],
        ["x/y"],
        [r"..\other"],
        ["C:other"],
        [""],
        [None],
    ],
)
def test_invalid_batch_fails_before_output(tmp_path, names):
    root = build_ledger(tmp_path)
    out = tmp_path / "out"
    with pytest.raises(ExporterError):
        export_many(root, names, out, html=True)
    assert not out.exists()


@pytest.mark.parametrize("bad_path", ["junit-results", "report.html"])
def test_existing_output_of_wrong_type_blocks_the_whole_batch(tmp_path, bad_path):
    root = build_ledger(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    collision = out / bad_path
    if bad_path == "report.html":
        collision.mkdir()
    else:
        collision.write_text("keep", encoding="utf-8")
    with pytest.raises(ExporterError, match=bad_path):
        export_many(root, ["ctrf", "junit"], out, html=True)
    assert list(out.iterdir()) == [collision]
    if collision.is_file():
        assert collision.read_text(encoding="utf-8") == "keep"


def test_bad_attachment_policy_is_rejected_before_outputs(tmp_path):
    root = build_ledger(tmp_path)
    out = tmp_path / "batch"
    with pytest.raises(ExporterError, match="unknown attachment policy"):
        export_many(root, FORMATS, out, attachments="unexpected", html=True)
    assert not out.exists()


def test_cli_default_batch_and_single_destination_are_distinct(tmp_path, capsys):
    root = build_ledger(tmp_path)
    assert main(["export", str(root), "--to", "ctrf", "--to", "junit", "--html"]) == 0
    assert (root / "report.html").is_file()
    assert (root / "ctrf-results" / "ctrf-report.json").is_file()
    assert _files(root / "junit-results")
    assert "report.html" in capsys.readouterr().out
    out = tmp_path / "single"
    assert main(["export", str(root), "--to", "ctrf", "-o", str(out)]) == 0
    assert (out / "ctrf-report.json").is_file()
    assert not (out / "ctrf-results").exists()


@pytest.mark.parametrize("extra", [["--html"], ["--to", "junit"]])
def test_cli_batch_root_contains_separate_outputs(tmp_path, extra):
    root = build_ledger(tmp_path)
    out = tmp_path / "results"
    assert (
        main(["export", str(root), "--to", "ctrf", "--attachments", "none", "-o", str(out), *extra])
        == 0
    )
    assert (out / "ctrf-results" / "ctrf-report.json").is_file()
    assert (out / "report.html").exists() == ("--html" in extra)
    assert (out / "junit-results").exists() == ("junit" in extra)
    assert not any(path.name == "attachments" for path in out.rglob("*"))


def test_cli_names_unknown_second_exporter_before_writing(tmp_path, capsys):
    root = build_ledger(tmp_path)
    out = tmp_path / "results"
    assert (
        main(
            [
                "export",
                str(root),
                "--to",
                "ctrf",
                "--to",
                "unknown-batch-format",
                "--html",
                "-o",
                str(out),
            ]
        )
        == 2
    )
    assert "unknown exporter" in capsys.readouterr().err
    assert not out.exists()
