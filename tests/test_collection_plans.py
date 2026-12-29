"""Plan validation can be reused only for identical source in one collection."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence import pytest_plugin
from testence.contracts import load_plan
from testence.contracts._validation import ContractError
from testence.contracts.plan import collection_plan_loader
from tests.test_contracts import _write_plan
from tests.test_ui_policy import plan


@pytest.mark.parametrize("suffix", [".md", ".json"])
def test_same_size_edit_same_mtime_and_unreadable_plan_are_seen(tmp_path, suffix):
    source = tmp_path / ("plan" + suffix)
    if suffix == ".md":
        _write_plan(source, plan())
    else:
        source.write_text(json.dumps(plan()), encoding="utf-8")
    initial = source.stat()
    read = collection_plan_loader()
    original = read(source)
    raw = source.read_text(encoding="utf-8")
    source.write_text(raw.replace("Saved", "Ready"), encoding="utf-8")
    os.utime(source, ns=(initial.st_atime_ns, initial.st_mtime_ns))
    assert source.stat().st_size == initial.st_size
    changed = read(source)
    assert changed == load_plan(source)
    assert changed.digest != original.digest
    assert original.assertions[0].expected == "Saved"
    assert changed.assertions[0].expected == "Ready"
    source.write_text(raw.replace('"schema"', '"schEma"'), encoding="utf-8")
    with pytest.raises(ContractError):
        read(source)
    source.unlink()
    with pytest.raises(ContractError, match="cannot read"):
        read(source)


def test_one_parse_with_fresh_reads_and_separate_nested_extensions(tmp_path, monkeypatch):
    from testence.contracts import plan as plans

    source = _write_plan(tmp_path / "source.md", plan())
    other = _write_plan(tmp_path / "other.md", plan())
    parses = []
    reads = []
    parse = plans._parse_plan
    read = Path.read_text

    def counted_parse(path, text):
        parses.append(path)
        return parse(path, text)

    def counted_read(path, *args, **kwargs):
        reads.append(path)
        return read(path, *args, **kwargs)

    monkeypatch.setattr(plans, "_parse_plan", counted_parse)
    monkeypatch.setattr(Path, "read_text", counted_read)
    load = collection_plan_loader()
    a, b = load(source), load(source)
    a.extensions["x-testence-ui"]["a.visible"]["actions"][0]["method"] = "fill"
    for fresh in (b, load(source), load(other), collection_plan_loader()(source)):
        assert fresh.extensions["x-testence-ui"]["a.visible"]["actions"][0]["method"] == "click"
    assert reads == [source, source, source, other, source]
    assert parses == [source, other, source]


def test_collection_checks_each_marker_against_the_current_plan(tmp_path):
    _write_plan(tmp_path / "source.md", plan())
    load = collection_plan_loader()

    def resolve(claim):
        marker = pytest.mark.testence(plan="source.md", case_id="save", claims=[claim]).mark
        item = SimpleNamespace(get_closest_marker=lambda name: marker)
        return pytest_plugin._resolve_contract(item, tmp_path, plan_loader=load)

    assert resolve("stored").claims == ("stored",)
    with pytest.raises(ContractError, match="does not declare"):
        resolve("stale")
    assert resolve("visible").claims == ("visible",)


def test_new_destination_outside_collection_root_is_rejected_even_for_a_known_plan(
    tmp_path, monkeypatch
):
    root = tmp_path.resolve()
    path = _write_plan(root / "source.md", plan())
    load = collection_plan_loader()
    marker = pytest.mark.testence(plan="source.md", case_id="save", claims=["visible"]).mark
    item = SimpleNamespace(get_closest_marker=lambda name: marker)
    assert pytest_plugin._resolve_contract(item, root, plan_loader=load).plan.path == path
    resolve = Path.resolve

    def moved(source, *args, **kwargs):
        if source == path:
            return root.parent / "source.md"
        return resolve(source, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", moved)
    with pytest.raises(ContractError, match="inside the repository"):
        pytest_plugin._resolve_contract(item, root, plan_loader=load)


def test_existing_identity_does_not_compute_an_unused_fallback(monkeypatch):
    item = SimpleNamespace(stash=pytest.Stash())
    value = dict(
        project_id="shop", case_id="save", variant_id="reviewed", parameters={"width": "id"}
    )
    item.stash[pytest_plugin._IDENTITY_KEY] = value

    def unexpected(*args, **kwargs):
        pytest.fail("unnecessary fallback identity")

    monkeypatch.setattr(pytest_plugin, "source_case_id", unexpected)
    monkeypatch.setattr(pytest_plugin, "variant_id", unexpected)
    assert pytest_plugin._static_identity(item, "shop", "test_save.py::test_case[1]") == value


def test_uncollected_item_still_has_fallback_identity():
    item = SimpleNamespace(stash=pytest.Stash())
    name = "test_save.py::test_case[1]"
    result = pytest_plugin._static_identity(item, "shop", name)
    assert result == dict(
        project_id="shop",
        case_id=pytest_plugin.source_case_id(name),
        variant_id=pytest_plugin.variant_id({}, nodeid=name)[0],
        parameters={},
    )
