"""CPU upper estimate for building within locators. No browser, driver or network."""

import json
import sys
from collections import Counter, OrderedDict
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from types import SimpleNamespace

from inventory import candidate
from playwright._impl._frame import Frame as Impl
from playwright.sync_api import Frame, Locator
from selector_cost import LIMIT, Queries

from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import is_scan_css
from testence.evidence import read_serial_ledger


def workload(root):
    # Preserve equality, ordering and per-attempt boundaries. No saved names.
    groups = []
    opened = {}
    for e in read_serial_ledger(root):
        if e["kind"] == "test.start":
            assert not opened
            groups.append([])
            children, owners = {}, {}
        if e["kind"] not in ("step.start", "step.end"):
            continue
        key = (e["proof_id"], e["step"])
        if e["kind"] == "step.start":
            assert key not in opened
            opened[key] = e.get("target") or ""
            continue
        text = opened.pop(key)
        kind = text.partition("=")[0]
        if (
            e["status"] != "ok"
            or e.get("fingerprint_kept")
            or kind not in ("role", "label")
            or " nth=" in text
            or not candidate(text, kind)
        ):
            continue
        field, _, parent = text.partition(" within=(")
        address = owners.setdefault(parent, len(owners))
        n = children.setdefault(field, len(children))
        owner = Target("css", f'.row:has(strong:text-is("Строка {address}"))')
        target = (
            Target("role", "button", name=f"Поле {n}", within=owner)
            if kind == "role"
            else Target("label", f"Поле {n}", within=owner)
        )
        groups[-1].append(target)
    assert not opened and len(groups) == 24 and sum(map(len, groups)) == 299
    return groups


def isolated():
    # The sync locator factory needs a Frame, its loop, and a dispatcher
    # pointer. No transport is installed. Any attempted call must fail.
    frame = object.__new__(Impl)
    frame._loop = frame._dispatcher_fiber = None
    frame._connection = SimpleNamespace(_dispatcher_fiber=None)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine._scope = engine._page = Frame(frame)
    return engine


class Prefixes:
    def __init__(self, engine):
        self.engine = engine
        self.children, self.parents = OrderedDict(), OrderedDict()
        self.counts = Counter()

    def compile(self, page, target):
        locator = self.engine._locate(target)
        parent = target.within
        assert type(locator) is Locator and parent.kind == "css" and parent.within is None
        assert target.nth is None and parent.nth is None and target.kind in ("role", "label")
        if parent in self.parents:
            self.parents.move_to_end(parent)
            self.counts["parent"] += 1
        else:
            parts = outcome_snapshot._LIST.fullmatch(parent.value)
            assert parts and not parts[3] and is_scan_css(page.locator(parent.value), parent.value)
            if len(self.parents) == LIMIT:
                self.parents.popitem(last=False)
            self.parents[parent] = outcome_snapshot._rows(page, parts[1], parts[2])
        field = replace(target, within=None)
        if field in self.children:
            self.children.move_to_end(field)
            self.counts["child"] += 1
        else:
            if len(self.children) == LIMIT:
                self.children.popitem(last=False)
            self.children[field] = self.engine._locate(field)
        child = self.children[field]
        assert locator._impl_obj._selector == f"{parent.value} >> {child._impl_obj._selector}"
        scoped = self.parents[parent].locator(child)
        return (
            page.locator("testence_scan=start")
            .or_(scoped.first.locator("testence_scan=fingerprint"))
            .or_(page.locator("testence_scan=end"))
        )


def run(groups, engine, factory):
    keys = []
    counts = Counter()
    wall = perf_counter_ns()
    cpu = process_time_ns()
    for group in groups:
        plans = factory(engine)
        for target in group:
            built = plans.compile(engine._page, target)
            keys.append(built._impl_obj._selector)
        counts.update(plans.counts)
    return keys, counts, (perf_counter_ns() - wall) / 1e6, (process_time_ns() - cpu) / 1e6


def main(root, output):
    assert version("playwright") == "1.62.0"
    groups = workload(root)
    engine = isolated()
    data = []
    for i in range(-1, 20):
        rows = [None, None]
        for j in (i % 2, 1 - i % 2):
            rows[j] = run(groups, engine, (Queries, Prefixes)[j])
        a, b = rows
        assert a[0] == b[0] and len(a[0]) == 299
        assert b[1] == {"parent": 230, "child": 138}
        if i >= 0:
            data.append([a[2:], b[2:]])
    wall_a, wall_b = ([pair[j][0] for pair in data] for j in (0, 1))
    print(
        "299 builds",
        dict(b[1]),
        "median ms",
        round(median(wall_a), 3),
        round(median(wall_b), 3),
        "median paired delta ms",
        round(median(a - b for a, b in zip(wall_a, wall_b, strict=True)), 3),
        "wins",
        sum(a > b for a, b in zip(wall_a, wall_b, strict=True)),
    )
    print(
        "total ms",
        round(sum(wall_a), 2),
        round(sum(wall_b), 2),
        "cpu ms",
        *[round(sum(pair[j][1] for pair in data), 2) for j in (0, 1)],
    )
    with output.open("x", encoding="utf-8") as file:
        json.dump(data, file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
