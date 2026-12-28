"""Fresh contexts and observable, owned shutdown under worker browser reuse."""

from __future__ import annotations

import json
import zipfile
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace

import pytest

from testence.debug import debug
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.loopback import serving_port

PARALLEL_CASES = {f"test_contexts.py::test_parallel[{case}]" for case in range(8)}
ALL_CASES = PARALLEL_CASES | {
    f"test_contexts.py::{case}"
    for case in ("test_a_seed", "test_b_isolated", "test_c_failed_case", "test_d_after_failure")
}


def _worker_pids(consumer, *, workers, cases):
    """Read every record strictly; missing or corrupt observations cannot prove reuse."""
    paths = sorted(consumer.glob("pids-*.jsonl"))
    assert {path.stem.removeprefix("pids-") for path in paths} == workers
    records = []
    pids = []
    for path in paths:
        worker = path.stem.removeprefix("pids-")
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        assert rows
        for row in rows:
            assert isinstance(row, dict) and set(row) == {"worker", "case", "pid"}
            assert row["worker"] == worker
            assert type(row["pid"]) is int and row["pid"] > 0
            assert isinstance(row["case"], str) and row["case"] in cases
        assert len({row["pid"] for row in rows}) == 1
        pids.append(rows[0]["pid"])
        records.extend(rows)
    assert len(records) == len(cases)
    assert {row["case"] for row in records} == cases
    assert len(set(pids)) == len(workers)
    return pids


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "blank",
        "malformed",
        "partial",
        "missing-worker",
        "unexpected-worker",
        "duplicate-case",
        "missing-case",
        "changed-pid",
        "same-pid",
        "invalid-pid",
        "unknown-case",
        "wrong-worker",
    ],
)
def test_pid_receipt_requires_all_workers_cases_and_stable_distinct_pids(tmp_path, fault):
    for worker in range(4):
        rows = [
            {
                "worker": f"gw{worker}",
                "case": f"test_contexts.py::test_parallel[{case}]",
                "pid": 100 + worker,
            }
            for case in (worker * 2, worker * 2 + 1)
        ]
        if worker == 0:
            if fault == "duplicate-case":
                rows[1] = dict(rows[0])
            elif fault == "missing-case":
                rows.pop()
            elif fault == "changed-pid":
                rows[1]["pid"] = 999
            elif fault == "same-pid":
                for row in rows:
                    row["pid"] = 101
            elif fault == "invalid-pid":
                rows[0]["pid"] = True
            elif fault == "unknown-case":
                rows[0]["case"] = "unplanned case"
            elif fault == "wrong-worker":
                rows[0]["worker"] = "gw1"
        text = "".join(json.dumps(row) + "\n" for row in rows)
        if worker == 0 and fault in {"blank", "malformed", "partial"}:
            text += {"blank": "\n", "malformed": "not-json\n", "partial": '{"worker":'}[fault]
        (tmp_path / f"pids-gw{worker}.jsonl").write_text(text, encoding="utf-8")
    if fault == "missing-worker":
        (tmp_path / "pids-gw0.jsonl").unlink()
    elif fault == "unexpected-worker":
        (tmp_path / "pids-gw4.jsonl").write_text("{}\n", encoding="utf-8")
    if fault is None:
        assert (
            len(
                set(
                    _worker_pids(
                        tmp_path, workers={f"gw{i}" for i in range(4)}, cases=PARALLEL_CASES
                    )
                )
            )
            == 4
        )
    else:
        with pytest.raises((AssertionError, json.JSONDecodeError)):
            _worker_pids(tmp_path, workers={f"gw{i}" for i in range(4)}, cases=PARALLEL_CASES)


@pytest.fixture
def consumer(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            api = self.path.startswith("/api/")
            body = (
                json.dumps(
                    {"source": "server", "authorization": self.headers.get("Authorization")}
                ).encode()
                if api
                else b"<h1>Healthy page</h1>"
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json" if api else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with serving_port(Handler) as port:
        _write_consumer_project(tmp_path, port)
        yield tmp_path


def _write_consumer_project(tmp_path, port):
    settings = {
        "auth": "none",
        "base_url": f"http://127.0.0.1:{port}",
        "evidence": {"trace": "on"},
        "extra": {
            "parallel": {"enabled": True, "accounts": "isolated", "cleanup": "asserted-absence"}
        },
    }
    (tmp_path / "testence.json").write_text(json.dumps(settings), encoding="utf-8")
    (tmp_path / "test_contexts.py").write_text(
        """import json
from pathlib import Path
import pytest
from testence.engine import Target

def clean(ex):
 ex.goto('/')
 assert ex.engine.eval_js("() => [document.cookie, localStorage.getItem('leak'),sessionStorage.getItem('leak'),window.leak || null]") == ['',None,None,None]
 session=ex.engine._browser.new_browser_cdp_session()
 pid=next(p['id'] for p in session.send('SystemInfo.getProcessInfo')['processInfo'] if p['type']=='browser')
 session.detach()
 worker=ex.writer.worker or 'controller'
 record={'worker':worker,'case':ex.test_id,'pid':pid}
 with Path(f'pids-{worker}.jsonl').open('a',encoding='utf-8') as stream: stream.write(json.dumps(record)+'\\n')
 ex.expect_text(Target('role','heading',name='Healthy page'),'Healthy page')

def test_a_seed(ex):
 clean(ex)
 ex.engine.eval_js("() => {document.cookie='leak=yes';localStorage.setItem('leak','yes');sessionStorage.setItem('leak','yes');window.leak='yes'}")
 ex.engine.set_extra_http_headers({'Authorization':'Bearer synthetic-test'})
 ex.route('**/api/probe', body='{"source":"injected"}', content_type='application/json')
 assert ex.engine.eval_js("async () => (await (await fetch('/api/probe')).json()).source") == 'injected'
 assert ex.engine.network_log()[-1].mocked

def test_b_isolated(ex):
 assert not ex.engine.network_log()
 clean(ex)
 assert ex.engine.eval_js("async () => await (await fetch('/api/probe')).json()") == {'source':'server','authorization':None}
 assert not ex.engine.network_log()[-1].mocked

def test_c_failed_case(ex):
 clean(ex)
 ex.engine.timeout_ms=100
 ex.expect_text(Target('role','heading',name='Healthy page'),'wrong heading')

def test_d_after_failure(ex):
 clean(ex)
 assert ex.engine.eval_js("async () => await (await fetch('/api/probe')).json()") == {'source':'server','authorization':None}

@pytest.mark.testence_parallel
@pytest.mark.parametrize('case',range(8))
def test_parallel(case,ex,testence_namespace):
 clean(ex)
 path=Path(testence_namespace.marker)
 path.write_text(str(case))
 assert path.read_text()==str(case)
 path.unlink()
 assert not path.exists()
""",
        encoding="utf-8",
    )


@pytest.mark.parametrize("video", ["off", "retain-on-failure", "on"])
def test_reuse_preserves_context_isolation_and_failure_trace(consumer, video):
    _check_recording(consumer, video, custom=False)


@pytest.mark.parametrize("video", ["off", "retain-on-failure"])
def test_wrapped_engine_retains_its_own_startup_contract(consumer, video):
    # A third-party wrapper owns its startup contract, even when it
    # delegates everything else to the built-in engine.
    (consumer / "conftest.py").write_text(
        """from testence import pytest_plugin
original = pytest_plugin.create_engine

class Wrapper:
    def __init__(self, settings):
        self.engine = original(settings)

    def __getattr__(self, key):
        return getattr(self.engine, key)

pytest_plugin.create_engine = Wrapper
""",
        encoding="utf-8",
    )
    _check_recording(consumer, video, custom=True)


def _check_recording(consumer, video, *, custom):
    settings = json.loads((consumer / "testence.json").read_text())
    settings["evidence"]["video"] = video
    (consumer / "testence.json").write_text(json.dumps(settings))
    result = debug(consumer, "test_contexts.py", browser_reuse=True, allow_multiple=True)
    assert result["exit_code"] == 1 and not result["timed_out"]
    assert result["summary"]["execution"] == {"passed": 11, "failed": 1}
    assert len(set(_worker_pids(consumer, workers={"controller"}, cases=ALL_CASES))) == 1
    assert any("Healthy page" in p["aria"] for p in result["failure_packs"])
    from pathlib import Path

    traces = list(Path(result["run_dir"]).rglob("trace.zip"))
    assert len(traces) == len({p.parent for p in traces}) == 12
    for path in traces:
        with zipfile.ZipFile(path) as trace:
            assert trace.testzip() is None and trace.read("trace.trace")
    videos = list(Path(result["run_dir"]).rglob("*.webm"))
    assert len(videos) == {"on": 12, "retain-on-failure": 1, "off": 0}[video]
    assert len({p.parent for p in videos}) == len(videos)
    assert {p.parent for p in videos} <= {p.parent for p in traces}
    for path in videos:
        with path.open("rb") as stream:
            assert stream.read(4) == bytes.fromhex("1a45dfa3")
    assert result["phases"]["lifecycle_ms"]["browser.worker_close"] >= 0
    assert result["phases"]["lifecycle_ms"]["driver.stop"] >= 0
    assert result["phases"]["lifecycle_ms"]["context.release"] >= 0
    from testence.timing import load

    profile = load(result["run_dir"])["profile"]
    parts = {(r["scope"], r["phase"]): r for r in profile["preparation"]}
    for phase in ("page.create", "page.emulation", "page.observers", "trace.start"):
        assert parts["test", phase]["n"] == len(ALL_CASES)
        if custom:
            assert parts["worker", phase]["n"] == 1
        else:
            assert ("worker", phase) not in parts
        assert parts["test", phase]["nested_in"] == "context.configure"
    for phase in ("context.create", "context.configure"):
        assert ("worker", phase) not in parts
        assert parts["test", phase]["n"] == len(ALL_CASES)
    events = [
        json.loads(s) for s in (Path(result["run_dir"]) / "run.jsonl").read_text().splitlines()
    ]
    for phase in ("browser.launch", "browser.process_close", "driver.start", "driver.stop"):
        (entry,) = [e for e in events if e.get("lifecycle_phase") == phase]
        assert entry["ok"] and not entry.get("test")
    closed = [e for e in events if e.get("lifecycle_phase") == "context.close"]
    assert len(closed) == len(ALL_CASES)
    assert {e["test"] for e in closed} == ALL_CASES
    assert all(e["ok"] for e in closed)
    assert parts["test", "auth"]["skipped"] == len(ALL_CASES)
    assert parts["test", "trace.stop"]["n"] == len(ALL_CASES)
    assert parts["test", "trace.stop"]["nested_in"] == "recording"
    assert parts["test", "navigation.first"]["n"] == len(ALL_CASES)
    assert parts["test", "navigation.first"]["nested_in"] == "goto"
    events = [
        json.loads(line)
        for line in (Path(result["run_dir"]) / "run.jsonl").read_bytes().splitlines()
    ]
    _check_worker_phases(events, workers=1, tests=12, custom=custom)
    ends = [e for e in events if e["kind"] == "test.end"]
    assert len(ends) == 12 and {e["test"] for e in ends} == ALL_CASES
    recorded = []
    for event in ends:
        failed = event["test"] == "test_contexts.py::test_c_failed_case"
        assert event["status"] == ("failed" if failed else "passed")
        keep_video = video == "on" or (video == "retain-on-failure" and failed)
        entries = event["recordings"]
        assert [r["kind"] for r in entries] == (["trace", "video"] if keep_video else ["trace"])
        paths = [Path(result["run_dir"]) / r["path"] for r in entries]
        assert len({p.parent for p in paths}) == 1
        recorded.extend(paths)
    assert sorted(recorded) == sorted(traces + videos)


def _check_worker_phases(events, *, workers, tests, custom=False):
    def count(phase, *, test):
        matches = [
            e for e in events if e.get("lifecycle_phase") == phase and bool(e.get("test")) is test
        ]
        assert all(e["ok"] is True for e in matches)
        return len(matches)

    for phase in ("driver.start", "browser.launch", "browser.process_close", "driver.stop"):
        assert count(phase, test=False) == workers
    for phase in (
        "context.create",
        "context.configure",
        "context.close",
        "page.create",
        "trace.start",
    ):
        assert count(phase, test=True) == tests
        assert count(phase, test=False) == (workers if custom else 0)


def test_parallel_reuse_has_one_browser_per_worker_and_exact_cleanup(consumer):
    result = debug(
        consumer,
        "test_contexts.py::test_parallel",
        workers=4,
        allow_multiple=True,
        browser_reuse=True,
    )
    assert result["exit_code"] == 0 and result["summary"]["execution"] == {"passed": 8}
    assert (
        len(set(_worker_pids(consumer, workers={f"gw{i}" for i in range(4)}, cases=PARALLEL_CASES)))
        == 4
    )
    assert not list(consumer.glob("testence-*"))
    from pathlib import Path

    events = [
        json.loads(s)
        for p in Path(result["run_dir"]).glob("run*.jsonl")
        for s in p.read_text().splitlines()
    ]
    assert all(
        e["fingerprint"]["browser_reuse"] is True for e in events if e.get("kind") == "run.start"
    )
    assert len([e for e in events if e.get("lifecycle_phase") == "browser.worker_start"]) == 4
    assert len([e for e in events if e.get("lifecycle_phase") == "browser.worker_close"]) == 4
    _check_worker_phases(events, workers=4, tests=8)
    for phase in ("context.create", "page.create", "trace.start", "trace.stop", "context.close"):
        entries = [e for e in events if e.get("lifecycle_phase") == phase]
        assert len(entries) == len(PARALLEL_CASES)
        assert {e["test"] for e in entries} == PARALLEL_CASES
        assert all(e["ok"] for e in entries)


def test_reuse_launches_without_an_idle_context(consumer):
    (consumer / "test_owner.py").write_text(
        """
def test_two_users(ex, _testence_browser_owner):
    owner = _testence_browser_owner
    assert owner._context is owner._page is None
    browser = owner._browser
    assert browser.contexts == [ex.engine._context]
    ex.goto("/")
    ex.engine.eval_js("() => localStorage.setItem('user','first')")
    other = ex.engine.sibling()
    try:
        assert len(browser.contexts) == 2
        other.goto("/")
        assert other.eval_js("() => localStorage.getItem('user')") is None
    finally:
        other.stop()
    assert browser.contexts == [ex.engine._context]
    assert ex.engine.eval_js("() => localStorage.getItem('user')") == "first"
""",
        encoding="utf-8",
    )
    result = debug(consumer, "test_owner.py", browser_reuse=True)
    assert result["exit_code"] == 0, result["output_tail"]


@pytest.mark.parametrize(
    "setting",
    [
        {"cdp_url": "http://127.0.0.1:1"},
        {"execution_mode": "attached"},
        {"execution_mode": "warm"},
        {"extra": {"user_data_dir": "synthetic-unused-profile"}},
        {"extra": {"browser_reuse": "yes"}},
    ],
)
def test_reuse_refuses_incompatible_scope_before_browser_launch(consumer, setting):
    path = consumer / "testence.json"
    settings = json.loads(path.read_text())
    settings.update(setting)
    path.write_text(json.dumps(settings))
    result = debug(consumer, "test_contexts.py::test_b_isolated", browser_reuse=True)
    assert result["exit_code"] != 0
    assert not list(consumer.glob("pids-*.jsonl"))
    assert (
        "browser reuse requires isolated" in result["output_tail"]
        or "browser_reuse must be a boolean" in result["output_tail"]
    )


def test_stop_is_idempotent_and_failed_cleanup_is_visible():
    calls = []

    def close():
        calls.append("context")
        raise RuntimeError("synthetic broken transport")

    engine = PlaywrightCdpEngine()
    engine._context = SimpleNamespace(close=close)
    engine._browser = SimpleNamespace(close=lambda: calls.append("browser"))
    engine._pw = SimpleNamespace(stop=lambda: calls.append("driver"))
    engine._owns_context = engine._launched_here = True
    engine.stop()
    first = engine.wait_ledger()
    engine.stop()
    assert calls == ["context", "browser", "driver"]
    assert engine.wait_ledger() == first
    assert first[0]["op"] == "context.close" and first[0]["ok"] is False
    assert engine._pw is engine._browser is engine._context is None


def test_failed_sibling_configuration_closes_only_the_new_context(monkeypatch):
    calls = []
    context = SimpleNamespace(close=lambda: calls.append("child context"))
    owner = PlaywrightCdpEngine()
    owner._browser = SimpleNamespace(
        new_context=lambda **kwargs: context, close=lambda: pytest.fail("owner browser was closed")
    )
    owner._pw = SimpleNamespace(stop=lambda: pytest.fail("owner driver was stopped"))
    owner._owns_context = owner._launched_here = True

    def fail(_self):
        raise RuntimeError("synthetic context configure failure")

    monkeypatch.setattr(PlaywrightCdpEngine, "_configure_context", fail)
    with pytest.raises(RuntimeError, match="configure failure"):
        owner.sibling()
    assert calls == ["child context"]
    assert owner._pw is not None and owner._browser is not None


def test_failed_authentication_has_timing_without_running_the_case(consumer):
    (consumer / "conftest.py").write_text(
        """import testence.pytest_plugin as plugin
class Adapter:
 def authenticate(self, engine):
  engine.goto('/login')
  engine.goto('/redirect')
  raise RuntimeError('synthetic auth rejection')
plugin.from_settings=lambda settings: Adapter()
""",
        encoding="utf-8",
    )
    path = consumer / "testence.json"
    settings = json.loads(path.read_text())
    settings["auth"] = "form"
    path.write_text(json.dumps(settings))
    result = debug(consumer, "test_contexts.py::test_b_isolated", browser_reuse=True)
    assert result["exit_code"] == 1
    assert not list(consumer.glob("pids-*.jsonl"))
    from pathlib import Path

    events = [
        json.loads(s) for s in (Path(result["run_dir"]) / "run.jsonl").read_text().splitlines()
    ]
    timing = [e for e in events if e.get("lifecycle_phase") == "auth"]
    assert len(timing) == 1 and timing[0]["ok"] is False
    assert timing[0]["duration_ms"] >= 0
    first = [e for e in events if e.get("lifecycle_phase") == "navigation.first"]
    assert len(first) == 1 and first[0]["nested_in"] == "auth"
    assert 0 < first[0]["duration_ms"] <= timing[0]["duration_ms"]
    assert "/login" not in json.dumps(first)
    assert any(e.get("lifecycle_phase") == "browser.worker_close" for e in events)


def test_config_opt_in_and_mcp_use_the_same_worker_lifecycle(consumer):
    from testence.mcp import McpServer
    from tests.test_mcp import _call, _payload

    path = consumer / "testence.json"
    settings = json.loads(path.read_text())
    settings["extra"]["browser_reuse"] = True
    path.write_text(json.dumps(settings))
    result = _payload(
        _call(McpServer(consumer), "testence_debug", {"node": "test_contexts.py::test_b_isolated"})
    )
    assert result["exit_code"] == 0 and result["summary"]["execution"] == {"passed": 1}
    assert result["phases"]["lifecycle_ms"]["browser.worker_close"] >= 0
    invalid = _call(
        McpServer(consumer),
        "testence_debug",
        {"node": "test_contexts.py::test_b_isolated", "browser_reuse": "yes"},
    )
    assert invalid["isError"]


def test_interrupted_engine_phase_is_not_recorded_as_success():
    engine = PlaywrightCdpEngine()
    with pytest.raises(KeyboardInterrupt), engine._measure("synthetic interrupted phase"):
        raise KeyboardInterrupt()
    assert engine.wait_ledger()[-1]["ok"] is False
