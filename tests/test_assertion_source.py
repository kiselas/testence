"""Source locations stay local, line-accurate and fresh across directory changes."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from testence import oracle
from testence.api import Response
from testence.dsl import Actions
from testence.engine import NetRecord


def caller(path):
    code = "def at(line):\n    if line == 3:\n        return locate(1)\n    return locate(1)"
    ns = {"locate": oracle._source_location}
    exec(compile(code, str(path), "exec"), ns)
    return ns["at"]


def test_resolved_module_does_not_resolve_its_working_directory_again(tmp_path, monkeypatch):
    folder = tmp_path.resolve()
    module = folder / "specs" / "case.py"
    module.parent.mkdir()
    module.touch()
    monkeypatch.chdir(folder)
    seen = []
    resolve = Path.resolve

    def track(self, *args, **kwargs):
        seen.append(self)
        return resolve(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", track)
    at = caller(module)
    assert at(3) == "specs/case.py:3"
    assert at(4) == "specs/case.py:4"
    assert seen == [module, module]


def test_same_filename_and_frame_follow_the_current_directory(tmp_path, monkeypatch):
    left = tmp_path / "one" / "case.py"
    right = tmp_path / "two" / "case.py"
    for path in (left, right):
        path.parent.mkdir()
        path.touch()
    a, b = caller(left), caller(right)
    monkeypatch.chdir(tmp_path)
    assert [a(3), b(4)] == ["one/case.py:3", "two/case.py:4"]
    monkeypatch.chdir(right.parent)
    assert a(4) == "case.py:4"
    assert b(3) == "case.py:3"
    monkeypatch.chdir(tmp_path)
    assert a(4) == "one/case.py:4"


def test_relative_and_missing_filenames_keep_the_original_fallback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert caller(Path("generated") / "case.py")(3) == "generated/case.py:3"
    assert caller(Path("..") / "outside" / "case.py")(4) == "case.py:4"
    assert caller("<string>")(3) == "<string>:3"


def test_resolved_target_moving_outside_the_root_cannot_retain_an_old_path(tmp_path, monkeypatch):
    root = tmp_path / "root"
    source = root / "tests" / "link.py"
    target = root / "actual" / "spec.py"
    monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: root))

    def resolve(self, strict=False):
        if self == source:
            return target
        assert self == root
        return root

    monkeypatch.setattr(Path, "resolve", resolve)
    at = caller(source)
    assert at(4) == "actual/spec.py:4"
    target = tmp_path / "private" / "external.py"
    assert at(4) == "link.py:4"


def test_unbound_oracles_do_not_lookup_a_source_they_never_emit(monkeypatch):
    def unused(*args, **kwargs):
        pytest.fail("unbound comparisons have no assertion source")

    monkeypatch.setattr(oracle, "_source_location", unused)
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append((kind, data)))
    record = NetRecord("POST", "http://127.0.0.1/save", 201, 0, 1, response_body='{"id":1}')
    engine = SimpleNamespace(
        net_mark=lambda: 0, network_log=lambda: [record], wait_for_response=lambda *a, **kw: record
    )
    actions = Actions(engine, writer, "case")
    clicks = []
    monkeypatch.setattr(actions, "click", lambda *a, **kw: clicks.append(1))
    monkeypatch.setattr(actions, "settle", lambda ms: True)
    fields = {"id": 1}
    expected = oracle.ExpectedState.fields("row", fields)
    reads = []

    def read():
        reads.append(1)
        return Response(200, [], '{"id":1}')

    actions.verify("unit", fields, fields)
    actions.verify_state("unit", read, expected)
    oracle.save_and_verify(
        actions, None, name="unit", ui_view=lambda: fields, api_view=lambda: fields
    )
    oracle.save_and_verify_state(
        actions,
        None,
        name="unit",
        read=read,
        expected=expected,
        request=oracle.RequestExpectation("/save", "POST"),
    )
    assert len(clicks) == len(reads) == 2
    assert [kind for kind, _ in events] == ["oracle"] * 4
    assert all(event["ok"] for _, event in events)
    with pytest.raises(oracle.OracleFailed):
        actions.verify("unit", fields, {"id": 2})
    assert events[-1][1]["ok"] is False


@pytest.mark.parametrize("binding", [{"claim_id": "unit"}, {"assertion_id": "saved"}])
def test_half_a_binding_is_not_an_unbound_save(binding):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid bindings must fail before the action")

    actions = SimpleNamespace(click=forbidden, engine=SimpleNamespace(net_mark=forbidden))
    with pytest.raises(ValueError, match="supplied together"):
        oracle.save_and_verify_state(
            actions,
            None,
            name="unit",
            read=forbidden,
            expected=oracle.ExpectedState.fields("row", {"id": 1}),
            request=oracle.RequestExpectation("/save", "POST"),
            **binding,
        )
    with pytest.raises(ValueError, match="supplied together"):
        oracle.save_and_verify(
            actions, None, name="unit", ui_view=forbidden, api_view=forbidden, **binding
        )


def test_current_directory_alias_still_matches_a_canonical_module(tmp_path, monkeypatch):
    folder = tmp_path / "real"
    folder.mkdir()
    module = folder / "tests" / "case.py"
    module.parent.mkdir()
    module.touch()
    alias = tmp_path / "alias"
    resolve = Path.resolve
    monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: alias))

    def follow(self, strict=False):
        if self == alias:
            return folder.resolve()
        return resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", follow)
    assert caller(module)(3) == "tests/case.py:3"
