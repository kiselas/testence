"""A slow renderer and a still-visible login form need different verdicts."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.auth import Credentials, FormLoginAuth, LoginFailed, strategies
from testence.engine import Target


def form(monkeypatch, *, read_ms, visible, confirm_ms, timeout_ms=2500):
    clock = SimpleNamespace(ms=0)
    monkeypatch.setattr(strategies, "time", SimpleNamespace(monotonic=lambda: clock.ms / 1000))
    engine = Mock()
    engine.eval_js.return_value = []
    engine.count.return_value = 0
    engine.aria_snapshot.return_value = ""
    engine.cookies.return_value = []
    engine.storage_snapshot.return_value = {}
    engine.settle.return_value = True
    auth = FormLoginAuth(Credentials("synthetic", "private"), timeout_ms=timeout_ms)
    waits = []

    def observe(target):
        assert target == auth.password_target
        engine.settle.assert_called_once_with(timeout_ms)
        assert waits == [timeout_ms]
        clock.ms += read_ms
        return visible

    def wait(target, *, timeout_ms):
        assert target == auth.password_target
        if waits:
            clock.ms += confirm_ms
        waits.append(timeout_ms)

    engine.wait_while_visible.side_effect = wait
    engine.is_visible.side_effect = observe
    return auth, engine, waits


def test_slow_negative_read_needs_the_final_native_confirmation(monkeypatch):
    auth, engine, waits = form(monkeypatch, read_ms=540, visible=False, confirm_ms=4)
    assert auth.authenticate(engine).scheme == "form"
    assert waits == [2500, 300]
    engine.click.assert_called_once_with(auth.submit_target)
    engine.cookies.assert_called_once()


@pytest.mark.parametrize(
    ("read_ms", "visible", "confirm_ms", "timeout_ms", "budget", "calls"),
    [
        (1001, False, 0, 2500, 1000, 1),
        (900, False, 105, 2500, 1000, 2),
        (1, False, 301, 2500, 1000, 2),
        (301, True, 0, 2500, 300, 1),
        (245, True, 60, 2500, 300, 2),
        (101, False, 0, 100, 100, 1),
        (55, False, 46, 100, 100, 2),
    ],
)
def test_no_session_from_late_recheck(
    monkeypatch, read_ms, visible, confirm_ms, timeout_ms, budget, calls
):
    auth, engine, waits = form(
        monkeypatch, read_ms=read_ms, visible=visible, confirm_ms=confirm_ms, timeout_ms=timeout_ms
    )
    with pytest.raises(LoginFailed, match=rf"stayed hidden .*budget {budget} ms") as caught:
        auth.authenticate(engine)
    assert isinstance(caught.value.__cause__, TimeoutError)
    assert "private" not in str(caught.value)
    assert len(waits) == calls
    if calls == 2:
        assert 0 < waits[1] <= min(300, budget - read_ms + 1)
    engine.click.assert_called_once_with(auth.submit_target)
    engine.cookies.assert_not_called()
    engine.storage_snapshot.assert_not_called()


def test_explicit_success_does_not_use_the_default_recheck(monkeypatch):
    auth, engine, waits = form(monkeypatch, read_ms=1001, visible=True, confirm_ms=1001)
    auth.success_target = Target("css", "#dashboard")
    auth.authenticate(engine)
    engine.expect_visible.assert_called_once_with(auth.success_target, timeout_ms=2500)
    engine.is_visible.assert_not_called()
    assert waits == []


@pytest.mark.parametrize("initial", [True, False])
@pytest.mark.parametrize("after", [True, False, RuntimeError("private")])
def test_recheck_failure_names_only_a_confirmed_visible_field(monkeypatch, initial, after):
    auth, engine, _ = form(monkeypatch, read_ms=0, visible=initial, confirm_ms=0)
    failure = TimeoutError("native confirmation expired")
    engine.wait_while_visible.side_effect = [None, failure]
    engine.is_visible.side_effect = [initial, after]
    engine.eval_js.return_value = ["Invalid credentials"]
    with pytest.raises(LoginFailed) as caught:
        auth.authenticate(engine)
    message = str(caught.value)
    assert ("password field is still visible" in message) is (after is True)
    assert "private" not in message and "Invalid credentials" in message
    assert caught.value.__cause__ is failure
    assert engine.wait_while_visible.call_count == 2
    engine.click.assert_called_once_with(auth.submit_target)
    engine.cookies.assert_not_called()
    engine.storage_snapshot.assert_not_called()
