"""Guard the isolated diagnostic experiment without requiring a browser."""

import sys
import traceback
from types import SimpleNamespace

import pytest

from bench import click_stack as lab


def test_binding_pins_are_complete():
    assert set(lab.PIN) == {lab._connection, lab._sync_base}
    for pin in lab.PIN.values():
        assert len(bytes.fromhex(pin)) == 32


def test_locations_preserve_lines_and_recursion_without_frames():
    frame = sys._getframe()
    name = frame.f_code.co_filename
    number = frame.f_lineno
    rows = [(frame, number)] * 6 + [(frame, number - 1)]
    result = lab.capture(iter(rows), {name})
    native = traceback.StackSummary.extract(iter(rows), limit=10)
    native.reverse()
    assert result.format() == native.format()
    assert result.rows == [(name, n, frame.f_code.co_name) for _, n in rows]


def test_unknown_outer_frame_rejects_entire_capture():
    frame = sys._getframe()
    unknown = SimpleNamespace(f_code=SimpleNamespace(co_filename="<dynamic>"))
    assert lab.capture(iter([(frame, 1), (unknown, 2)]), {frame.f_code.co_filename}) is None


@pytest.mark.parametrize("reason", ["thread", "frame", "short", "unbounded", "unknown"])
def test_native_fallback_passes_the_original_caller_and_limit(monkeypatch, reason):
    frame = sys._getframe()
    proxy = lab.TraceSource(set(), False)
    if reason == "thread":
        proxy.thread = -1
    limit = {"short": 5, "unbounded": None}.get(reason, 10)
    supplied = frame.f_back if reason == "frame" else None
    original = traceback.extract_stack
    calls = []

    def record(f, limit):
        calls.append((f, limit))
        return original(f, limit)

    with monkeypatch.context() as m:
        m.setattr(traceback, "extract_stack", record)
        result = proxy.extract_stack(supplied, limit)
    assert isinstance(result, traceback.StackSummary)
    assert calls == [(supplied or frame, limit)]
    assert proxy.captures == 0 and proxy.fallbacks == int(reason == "unknown")


@pytest.fixture
def binding(monkeypatch):
    stub = SimpleNamespace(traceback=traceback, __file__=__file__)
    monkeypatch.setattr(lab, "_sync_base", stub)
    monkeypatch.setattr(lab, "check_binding", lambda: None)
    return stub


def test_exit_restores_module_even_on_failure(binding):
    with pytest.raises(ValueError, match="stop"), lab.isolated() as proxy:
        assert binding.traceback is proxy
        raise ValueError("stop")
    assert binding.traceback is traceback


def test_source_change_rejects_sample_after_restoration(binding, monkeypatch):
    with pytest.raises(RuntimeError, match="Changed source"), lab.isolated():
        monkeypatch.setattr(lab, "digest", lambda name: "changed")
    assert binding.traceback is traceback


def test_native_block_keeps_original_binding(binding):
    with lab.isolated(native=True) as proxy:
        assert proxy is None and binding.traceback is traceback


@pytest.mark.parametrize("fault", ["format", "text"])
def test_audit_reports_mismatch_only_after_native_command(binding, monkeypatch, fault):
    class BadStack:
        def format(self):
            if fault == "format":
                raise ValueError("broken")
            return ["wrong source"]

    monkeypatch.setattr(lab, "capture", lambda *_: BadStack())
    completed = False
    with pytest.raises(AssertionError, match="error stack changed"), lab.isolated(verify=True):
        result = binding.traceback.extract_stack(limit=10)
        assert isinstance(result, traceback.StackSummary)
        completed = True
    assert completed and binding.traceback is traceback


def test_actual_stack_is_capped_and_starts_at_caller():
    proxy = lab.TraceSource({sys._getframe().f_code.co_filename}, False)

    def nested(depth):
        if depth:
            return nested(depth - 1)
        return proxy.extract_stack(limit=10)

    result = nested(13)
    assert len(result.rows) == 10
    assert all(r[2] == "nested" for r in result.rows)
    assert "return proxy.extract_stack(limit=10)" in "".join(result.format())
    assert proxy.captures == 1 and not proxy.fallbacks
