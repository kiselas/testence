"""Source evidence must stay canonical, relative and fresh at every call."""

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from types import FunctionType

import pytest

from testence.assurance import ui_steps
from testence.debug import debug
from testence.export import LoadedRun
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.oracle import _source_location


def caller():
    return _source_location(1)


def at(path):
    # Use the same code at different filenames, without importing test subjects.
    return FunctionType(caller.__code__.replace(co_filename=str(path)), globals())


def expected(name):
    return f"{name}:{caller.__code__.co_firstlineno + 1}"


@pytest.mark.parametrize("filename", ["test_one.py", "проверка меню.py"])
@pytest.mark.parametrize("relative", [True, False])
def test_direct_file_resolves_once_per_observation(tmp_path, monkeypatch, filename, relative):
    monkeypatch.chdir(tmp_path)
    f = Path(filename) if relative else tmp_path / filename
    f.touch()
    observe = at(f)
    seen = []
    resolve = Path.resolve

    def track(path, *args, **kwargs):
        seen.append(path)
        return resolve(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "resolve", track)
        assert [observe(), observe()] == [expected(filename)] * 2
    assert seen == [f, f]


def test_two_modules_with_same_name_and_working_directory_changes(tmp_path, monkeypatch):
    left, right = tmp_path / "a", tmp_path / "b"
    for folder in (left, right):
        folder.mkdir()
        (folder / "test_file.py").touch()
    a, b = (at(d / "test_file.py") for d in (left, right))
    monkeypatch.chdir(tmp_path)
    assert a() == expected("a/test_file.py")
    assert b() == expected("b/test_file.py")
    monkeypatch.chdir(left)
    assert a() == b() == expected("test_file.py")
    monkeypatch.chdir(tmp_path)
    assert a() == expected("a/test_file.py")


def test_retargeted_alias_same_code_and_attempt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cwd = Path.cwd()
    alias = cwd / "case.py"
    observe = at(alias)
    for target, want in [
        (alias, "case.py"),
        (cwd / "suite" / "case.py", "suite/case.py"),
        (cwd / "other" / "case.py", "other/case.py"),
        (cwd.parent / "other" / "hidden.py", "case.py"),
        (cwd / "canonical.py", "canonical.py"),
        (alias, "case.py"),
    ]:
        with monkeypatch.context() as patch:
            patch.setattr(Path, "resolve", lambda p, strict=False: target if p == alias else p)
            assert observe() == expected(want)


@pytest.mark.parametrize(
    "name,real", [("TESTME~1.PY", "TestMenuLayout.py"), ("UPPER.py", "upper.py")]
)
def test_alias_spelling_follows_resolved_name(tmp_path, monkeypatch, name, real):
    monkeypatch.chdir(tmp_path)
    cwd = Path.cwd()
    with monkeypatch.context() as patch:
        patch.setattr(Path, "resolve", lambda p, strict=False: cwd / real if p.name == name else p)
        assert at(cwd / name)() == expected(real)


@pytest.mark.parametrize("broken", ["file", "directory", "cwd"])
@pytest.mark.parametrize("error", [PermissionError, ValueError])
@pytest.mark.parametrize("subdir", ["", "nested"])
def test_failed_resolution_falls_back_to_input_basename(
    tmp_path, monkeypatch, broken, error, subdir
):
    monkeypatch.chdir(tmp_path)
    cwd = Path.cwd()
    file = cwd / subdir / "test.py"
    observe = at(file)

    def resolve(p, strict=False):
        if p == (file if broken == "file" else cwd):
            raise error("not available")
        return p

    def fail():
        raise error("no directory")

    with monkeypatch.context() as patch:
        if broken == "cwd":
            patch.setattr(Path, "cwd", staticmethod(fail))
        else:
            patch.setattr(Path, "resolve", resolve)
        assert observe() == expected("test.py")


def test_alias_and_unreadable_directory_uses_input_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cwd = Path.cwd()

    def resolve(p, strict=False):
        if p == cwd:
            raise PermissionError
        return cwd / "internal.py"

    with monkeypatch.context() as patch:
        patch.setattr(Path, "resolve", resolve)
        assert at(cwd / "public.py")() == expected("public.py")


def test_working_directory_alias(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cwd = Path.cwd()
    root = cwd.parent / "physical"
    with monkeypatch.context() as patch:
        patch.setattr(Path, "resolve", lambda p, strict=False: root / p.relative_to(cwd))
        assert at(cwd / "parts" / "test.py")() == expected("parts/test.py")


def test_no_frame_or_pseudo_filename(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert at("<string>")() == expected("<string>")
    assert _source_location(depth=10_000) == "unknown"


@pytest.fixture
def amounts(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    (root / "amount.json").write_text('{"answer": 42}')
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with LoopbackHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def test_replay_preserves_all_three_source_lines(tmp_path, amounts):
    plan = {
        "schema": "testence/planspec/2",
        "project_id": "audit",
        "id": "sources",
        "title": "Observe the summary",
        "claims": [
            dict(id="amount", statement="See the seeded value", oracles=["ui", "api", "custom"])
        ],
        "scenarios": [dict(id="one", title="Compare", claims=["amount"])],
        "assertions": [
            dict(id=k, claim_id="amount", oracle=k, expected="42") for k in ("ui", "api", "custom")
        ],
        "x-testence-ui": {
            "ui": dict(
                check="expect_text",
                target="testid='total'",
                actions=[dict(method="click", target="testid='open'")],
            )
        },
    }
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": amounts})
    )
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    (tmp_path / "test_total.py").write_text("""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["amount"])
def test_amount(ex, testence_api):
    ex.goto("data:text/html,<button data-testid=open onclick='this.nextElementSibling.hidden=false'>Open</button><p hidden data-testid=total>42</p>")
    ex.click(Target("testid","open"))
    ex.expect_text(Target("testid","total"), "42", assertion_id="ui",claim_id="amount")
    ex.verify("response", {"answer":42}, testence_api.get_fresh("/amount.json").json, assertion_id="api",claim_id="amount")
    ex.verify("record", {"answer":42}, ex.read_js("Measure total", "()=>({answer:Number(document.querySelector('p').innerText)})"), assertion_id="custom",claim_id="amount", oracle_kind="custom")
""")
    result = debug(tmp_path, "test_total.py::test_amount")
    assert result["exit_code"] == 0, result["output_tail"]
    events = load_run(Path(result["run_dir"]))
    observations = [(e["oracle_kind"], e["source"]) for e in events if e["kind"] == "assertion"]
    assert observations == [
        (oracle, f"test_total.py:{line}") for line, oracle in enumerate(("ui", "api", "custom"), 8)
    ]
    assert list(ui_steps(events)) == ["ui"]
    assert [e["status"] for e in events if e["kind"] == "api.request"] == [200]
    assert LoadedRun.from_events(events).tests[0].assurance == "verified"
