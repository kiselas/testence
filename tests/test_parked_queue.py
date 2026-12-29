"""Synthetic tests for ParkedQueue without a real pytest-xdist dependency."""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from testence._xdist_handoff import ParkedQueue

ITEMS = ["t0", "t1", "t2", "t3"]


class Node:
    def __init__(self, gid: str = "gw0") -> None:
        self.gateway = types.SimpleNamespace(id=gid)


@pytest.fixture
def each(monkeypatch: pytest.MonkeyPatch) -> type:
    xdist = types.ModuleType("xdist")
    xdist.__version__ = "3.8.0"
    mod = types.ModuleType("xdist.scheduler.each")

    class EachScheduling:
        pass

    mod.EachScheduling = EachScheduling
    monkeypatch.setitem(sys.modules, "xdist", xdist)
    monkeypatch.setitem(sys.modules, "xdist.scheduler.each", mod)
    return EachScheduling


def make(cls: type, node: Node, pending: list, items: list) -> Any:
    sched = cls()
    sched._removed2pending = {node: pending}
    sched.node2collection = {node: items}
    sched.node2pending = {}
    return sched


def test_capture_keeps_identity_after_emptying(each: type) -> None:
    node, pending = Node(), [2, 3]
    replacement = Node("gw2")
    sched = make(each, node, pending, ITEMS)
    q = ParkedQueue.capture(sched, node, "t1")
    assert q is not None
    assert (q.source, q.first, q.selected) == ("gw0", 2, 4)
    assert q.pending is pending
    assert not q.transferred_to(replacement)
    sched.node2pending[replacement] = sched._removed2pending.pop(node)
    assert q.transferred_to(replacement)
    pending.clear()
    assert q.transferred_to(replacement)
    assert not q.transferred_to(node)
    assert (q.first, q.selected) == (2, 4)


def test_foreign_equal_list_is_not_transfer(each: type) -> None:
    node, other = Node(), Node("gw1")
    sched = make(each, node, [2, 3], ITEMS)
    q = ParkedQueue.capture(sched, node, "t1")
    assert q is not None
    sched.node2pending[other] = [2, 3]
    assert not q.transferred_to(other)
    sched.node2pending[other] = q.pending
    assert not q.transferred_to(node)
    assert q.transferred_to(other)
    q.pending.clear()
    sched.node2pending[other] = []
    assert not q.transferred_to(other)


@pytest.mark.parametrize(
    ("pending", "items", "crash", "ok"),
    [
        ([1], ["t0", "t1"], "t0", True),
        ([3], ITEMS, "t2", True),
        ([0, 1], ["t0", "t1"], "t0", False),
        ([], ITEMS, "t3", False),
        ([1, 2, 3, 4, 5], ITEMS, "t0", False),
        ([2, 3], ITEMS, "t0", False),
        ([2, 4], ITEMS, "t1", False),
    ],
)
def test_queue_bounds(each: type, pending: list, items: list, crash: str, ok: bool) -> None:
    node = Node()
    q = ParkedQueue.capture(make(each, node, pending, items), node, crash)
    assert (q is not None) is ok


@pytest.mark.parametrize("pending", [[True], [1, True], [True, 2]])
def test_bool_indices_rejected(each: type, pending: list) -> None:
    node = Node()
    items = ITEMS[: len(pending) + 1]
    assert ParkedQueue.capture(make(each, node, pending, items), node, "t0") is None


@pytest.mark.parametrize("version", ["3.8.1", "3.7.0", None])
def test_incompatible_version(
    each: type, monkeypatch: pytest.MonkeyPatch, version: str | None
) -> None:
    if version is None:
        monkeypatch.delitem(sys.modules, "xdist")
    else:
        monkeypatch.setattr(sys.modules["xdist"], "__version__", version)
    node = Node()
    assert ParkedQueue.capture(make(each, node, [2, 3], ITEMS), node, "t1") is None


def test_subclass_rejected(each: type) -> None:
    sub, node = type("Sub", (each,), {}), Node()
    assert ParkedQueue.capture(make(sub, node, [2, 3], ITEMS), node, "t1") is None
    assert ParkedQueue.capture(make(each, node, [2, 3], ITEMS), node, "t1") is not None


def test_controller_distinguishes_two_empty_queues_finishing_in_reverse_order(each, monkeypatch):
    from testence import pytest_plugin as plugin

    events = []
    writer = types.SimpleNamespace(
        worker="", emit=lambda kind, **data: events.append(dict(kind=kind, **data))
    )
    state = types.SimpleNamespace(closed=False, writer=writer, parked_queues=None)
    monkeypatch.setattr(plugin, "_ACTIVE_STATE", state)
    source, peer = Node("gw0"), Node("gw1")
    first, second = Node("gw2"), Node("gw3")
    sched = make(each, source, [2, 3], ITEMS)
    sched.node2collection[peer] = ITEMS
    sched._removed2pending[peer] = [2, 3]
    for old, new in [(source, first), (peer, second)]:
        plugin.pytest_testnodedown(old, "controlled")
        plugin.pytest_handlecrashitem("t1", types.SimpleNamespace(node=old), sched)
        new.workerinput = {}
        new.config = types.SimpleNamespace(stash={}, option=types.SimpleNamespace(dist="each"))
        plugin.pytest_configure_node(new)
        assert new.workerinput["testence_each_replacement"] is True
        sched.node2pending[new] = sched._removed2pending.pop(old)
        sched.node2pending[new].clear()
    plugin.pytest_testnodedown(second, None)
    plugin.pytest_testnodedown(first, None)
    plugin.pytest_testnodedown(first, None)
    assert not state.parked_queues
    assert [e["kind"] for e in events] == [
        "worker.crash",
        "worker.crash",
        "worker.handoff",
        "worker.handoff",
    ]
    assert [
        (e["crashed_worker"], e["replacement_worker"], e["first_index"], e["selected"])
        for e in events[2:]
    ] == [("gw1", "gw3", 2, 4), ("gw0", "gw2", 2, 4)]
