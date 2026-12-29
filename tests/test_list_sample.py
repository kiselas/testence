"""Read the actual list once when ready and never let a late or stale read pass."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from testence.dsl import Actions
from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

START = 10.0
DEADLINE = 11.0  # START + timeout_ms / 1000
TARGET = Target("css", "li")


class Clock:
    def __init__(self) -> None:
        self.now = START

    def monotonic(self) -> float:
        return self.now


class FakeLocator:
    def __init__(self, clock, reads, wait_until=None):
        self.clock = clock
        self.reads = list(reads)  # (texts, absolute time after the read)
        self.wait_until = wait_until
        self.read_count = 0
        self.waits = []

    def _sample(self):
        self.read_count += 1
        texts, after = self.reads.pop(0)
        self.clock.now = after
        return list(texts)

    def evaluate_all(self, expression, minimum):
        assert not self.waits
        values = self._sample()
        return values if len(values) >= minimum else None

    def all_inner_texts(self):
        assert len(self.waits) == 1
        return self._sample()

    def nth(self, index):
        return SimpleNamespace(wait_for=lambda **kwargs: self._wait(index, kwargs))

    def _wait(self, index, kwargs):
        self.waits.append((index, kwargs))
        if self.wait_until is not None:
            self.clock.now = self.wait_until


def make_engine(monkeypatch, reads, wait_until=None):
    clock = Clock()
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=clock.monotonic))
    locator = FakeLocator(clock, reads, wait_until)
    engine = PlaywrightCdpEngine(timeout_ms=1000)
    engine._locate = lambda target: locator
    return engine, locator


def test_ready_list_is_read_once(monkeypatch):
    engine, locator = make_engine(monkeypatch, [([" alpha ", "beta\n"], 10.1)])
    assert engine.read_texts_at_least(TARGET, 2) == ["alpha", "beta"]
    assert locator.read_count == 1
    assert locator.waits == []


def test_waits_for_mount_with_remaining_budget(monkeypatch):
    reads = [(["stale"], 10.25), ([" x ", "y", "z"], 10.5)]
    engine, locator = make_engine(monkeypatch, reads, wait_until=10.4)
    assert engine.read_texts_at_least(TARGET, 3) == ["x", "y", "z"]
    assert locator.waits == [(2, {"state": "attached", "timeout": 750})]
    assert locator.read_count == 2


def test_list_shrinks_after_mount(monkeypatch):
    reads = [(["stale"], 10.2), (["only"], 10.6)]
    engine, _ = make_engine(monkeypatch, reads, wait_until=10.5)
    with pytest.raises(AssertionError, match="read 1"):
        engine.read_texts_at_least(TARGET, 2)


def test_read_ending_exactly_at_deadline_passes(monkeypatch):
    engine, _ = make_engine(monkeypatch, [(["a", "b"], DEADLINE)])
    assert engine.read_texts_at_least(TARGET, 2) == ["a", "b"]


def test_read_after_deadline_is_late(monkeypatch):
    engine, _ = make_engine(monkeypatch, [(["a", "b"], DEADLINE + 0.001)])
    with pytest.raises(playwright_cdp.PlaywrightTimeoutError, match="late list text"):
        engine.read_texts_at_least(TARGET, 2)


def test_wait_consuming_budget_skips_second_read(monkeypatch):
    reads = [([], 10.25), (["a", "b"], 11.6)]
    engine, locator = make_engine(monkeypatch, reads, wait_until=11.5)
    with pytest.raises(playwright_cdp.PlaywrightTimeoutError, match="no time to confirm list text"):
        engine.read_texts_at_least(TARGET, 2)
    assert locator.read_count == 1


def test_first_sample_consuming_budget_never_starts_an_unbounded_wait(monkeypatch):
    engine, locator = make_engine(monkeypatch, [([], DEADLINE)])
    with pytest.raises(playwright_cdp.PlaywrightTimeoutError, match="no time to confirm"):
        engine.read_texts_at_least(TARGET, 1)
    assert locator.waits == []


def test_separate_reads_never_reuse_the_first_sample(monkeypatch):
    engine, locator = make_engine(monkeypatch, [(["old"], 10.1), (["new"], 10.2)])
    assert engine.read_texts_at_least(TARGET, 1) == ["old"]
    assert locator.read_count == 1
    assert engine.read_texts_at_least(TARGET, 1) == ["new"]
    assert locator.read_count == 2
    assert not locator.reads


@pytest.mark.parametrize("minimum", [0, 2])
def test_actions_keep_legacy_adapter_and_verify_final_count(minimum):
    calls = []

    class Legacy:
        def wait_for_count(self, target, required):
            calls.append(("wait", target, required))
            return required

        def read_all_texts(self, target):
            calls.append(("read", target))
            return []

    actions = SimpleNamespace(
        engine=Legacy(), step=lambda *args, **kwargs: nullcontext(), _read=lambda **kwargs: None
    )
    if minimum:
        with pytest.raises(AssertionError, match="expected at least 2"):
            Actions.texts(actions, TARGET, minimum=minimum)
        assert calls == [("wait", TARGET, minimum), ("read", TARGET)]
    else:
        assert Actions.texts(actions, TARGET, minimum=minimum) == []
        assert calls == [("read", TARGET)]
