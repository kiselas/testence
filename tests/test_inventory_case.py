"""An isolated reference should never change the whole-run inventory."""

import json
from pathlib import Path

import pytest

from testence import inventory, metrics
from testence.cli import main
from tests.test_inventory_scope import _event, _step


def _case(variant, page, target, **extra):
    fields = {"variant_id": variant, "proof_id": f"proof-{variant}", **extra}
    first, last = _step(page, target, **fields)
    last.update(status="ok")
    return [
        _event("test.start", **fields),
        first,
        last,
        _event("api.request", url=page + "/call", **fields),
        _event("test.end", status="passed", **fields),
    ]


def _run(monkeypatch):
    rows = [
        *_case("mobile", "/pay", "role='button'"),
        *_case("desktop", "/pay", "role='link'"),
        *_case("mobile", "/pay", "role='tab'", case_id="sibling", proof_id="sibling"),
    ]
    monkeypatch.setattr(metrics, "load_run", lambda root: rows)
    return rows


def test_cli_scopes_files_and_never_uses_another_variant_or_the_full_merge(
    tmp_path, monkeypatch, capsys
):
    _run(monkeypatch)
    args = ["inventory", "runs/local", "--out", str(tmp_path), "--json"]
    assert main(args) == 0
    full = json.loads(capsys.readouterr().out)
    path = Path(full["pages"][0]["path"])
    previous = path.read_bytes()
    assert full["pages"][0]["targets"] == 3
    assert "scope" not in full
    outputs = set()
    for variant, target, absent in [("mobile", "button", "link"), ("desktop", "link", "button")]:
        command = [*args, "--case-id", "pay", "--variant-id", variant]
        assert main(command) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["scope"] == {"project_id": "shop", "case_id": "pay", "variant_id": variant}
        assert result["pages"][0]["targets"] == 1
        output = Path(result["pages"][0]["path"])
        assert output.parent.parent == tmp_path / "cases"
        outputs.add(output)
        text = output.read_text(encoding="utf-8")
        assert f"role='{target}'" in text
        assert f"role='{absent}'" not in text and "role='tab'" not in text
        assert main(command) == 0
        assert json.loads(capsys.readouterr().out)["pages"][0]["status"] == "unchanged"
    assert len(outputs) == 2
    assert path.read_bytes() == previous


@pytest.mark.parametrize(
    "options",
    [
        ["--case-id", "missing"],
        ["--case-id", "pay"],
        ["--variant-id", "mobile"],
        ["--case-id", "pay", "--variant-id", "unknown"],
        ["--case-id", "pa", "--variant-id", "mobile"],
    ],
)
def test_bad_or_ambiguous_request_writes_nothing(tmp_path, monkeypatch, options):
    _run(monkeypatch)
    assert main(["inventory", "runs/local", "--out", str(tmp_path), *options]) == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "field", ["test", "project_id", "case_id", "variant_id", "worker", "attempt_id", "proof_id"]
)
def test_foreign_completion_cannot_join_a_case(field):
    rows = _case("mobile", "/pay", "role='button'")
    rows[2][field] = "different"
    with pytest.raises(inventory.InventoryError, match="unmatched"):
        inventory._case_events(rows, "pay", "mobile")


def test_unknown_project_is_not_resolved_by_start_order():
    rows = _case("mobile", "/pay", "button") + _case("mobile", "/pay", "link", project_id="other")
    with pytest.raises(inventory.InventoryError, match="multiple projects"):
        inventory._case_events(rows, "pay", None)


def test_one_variant_is_resolved_and_all_retries_are_retained():
    rows = _case("mobile", "/pay", "button")
    rows[-1].update(status="failed", rerun=True)
    rows.extend(_case("mobile", "/pay", "link", attempt_id="a2", proof_id="two"))
    scope, selected = inventory._case_events(rows, "pay", None)
    assert scope["variant_id"] == "mobile"
    assert selected == rows


@pytest.mark.parametrize("damage", ["different", "missing"])
def test_existing_scoped_file_requires_matching_ownership(tmp_path, monkeypatch, damage):
    _run(monkeypatch)

    def write():
        return inventory.inventory("runs/local", tmp_path, case_id="pay", variant_id="mobile")

    file = Path(write()["pages"][0]["path"])
    text = file.read_text(encoding="utf-8").replace(
        '"variant_id": "mobile"', '"variant_id": "other"'
    )
    if damage == "missing":
        text = "## Notes <!-- manual -->\n\nSave this.\n"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(inventory.InventoryError):
        write()
    assert file.read_text(encoding="utf-8") == text


def test_case_id_is_not_a_filesystem_path(tmp_path, monkeypatch):
    rows = _case("mobile", "/pay", "button", case_id="../../pay")
    monkeypatch.setattr(metrics, "load_run", lambda root: rows)
    result = inventory.inventory("runs/local", tmp_path, case_id="../../pay")
    path = Path(result["pages"][0]["path"]).resolve()
    assert path.parent.parent == (tmp_path / "cases").resolve()
