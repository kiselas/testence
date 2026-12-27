"""Read sanitized S8-375 ledgers and timers only. No driver or project imports."""

import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from typing import NamedTuple

# These are unbound synchronization points in the pinned synthetic module.
# Never let a missing assertion move a bound step into this set.
SYNC = {
    ("banquets.ru.core-447", "default", "s80"): (355, 0),
    ("banquets.ru.core-447", "default", "s91"): (355, 0),
    ("banquets.ru.core-465", "default", "s143"): (839, 1),
}
ARCHIVES = tuple("s8295-ch" + tag + "-pairedcss" for tag in ("y", "z", "aa", "ab", "ac", "ad"))
FAMILIES = {"summary total": 65, "section row": 23, "first metric": 14}
Position = tuple[str, str, str]


def family(target):
    """Fixed groups from the archived steps. Never emit target text as a label."""
    if target == "css='.banquet-summary .banquet-total dd'":
        return "summary total"
    if target == "css='.serving-metrics > span:first-child strong'":
        return "first metric"
    if re.fullmatch(
        r"""css='section:has\(>h2:text-is\("[^"\\\r\n]+"\)\) \.banquet-row > span'""", target
    ):
        return "section row"
    return None


def sync_step(event):
    return (event.get("case_id"), event.get("variant_id"), event.get("step")) in SYNC


class Context(NamedTuple):
    immediate: tuple | None
    source: tuple | None
    binding: tuple
    family: str | None = None

    @property
    def label(self):
        if self.source is None:
            return "initial"
        _, method, commands, _, _ = self.source
        if method:
            return (
                method
                if method
                in {
                    "click",
                    "expect_text",
                    "expect_value",
                    "fill",
                    "expect_visible",
                    "expect_disabled",
                }
                else "other DSL"
            )
        return {
            ("reload",): "reload",
            ("evaluate",): "evaluate",
            ("input_value", "other", "press"): "press group",
            ("input_value", "wait_for"): "wait group",
        }.get(commands, "other commands")


class Wait(NamedTuple):
    seq: int
    context: Context
    calls: int
    send_ns: int
    own_ns: int


def positive(value):
    assert type(value) is int and value > 0
    return value


def reconcile(group, items, measurements):
    assert group is not None
    assert positive(group["n"]) == positive(group["outcomes"]["ok"]["n"]) == len(items)
    if "text_probes" not in group:
        return
    counters = group["text_probes"]
    assert set(counters) == {"measured", "repeated", "timeouts", "requested_ms", "elapsed_us"}
    assert all(type(v) is int and v >= 0 for v in counters.values())
    assert counters["measured"] == len(items)
    assert counters["repeated"] == sum(item.calls > 1 for item in items)
    assert counters["timeouts"] == sum(item.calls - 1 for item in items)
    assert (
        bool(counters["timeouts"]) == bool(counters["requested_ms"]) == bool(counters["elapsed_us"])
    )
    assert (
        counters["elapsed_us"] * 1000
        <= sum(item.own_ns for item in items) + 500 * counters["repeated"]
    )
    if measurements is not None:
        measurements.append((tuple(item.seq for item in items), counters))


def read_steps(events, clocks, run, *, require_totals=False, measurements=None):
    """Match the entire serial stream before using a subset for timing."""
    active = None
    seen = set()
    proofs = set()
    workers = set()
    stack: list[tuple[str, list[dict]]] = []
    children: Counter[tuple[str, str]] = Counter()
    result: dict[Position, Wait] = {}
    previous = source = None
    last = 0
    rows = iter(clocks)
    items: list[Wait] = []
    group = None
    for e in events:
        kind = e["kind"]
        seq = positive(e["seq"])
        assert seq > last
        last = seq
        if kind not in {
            "test.start",
            "test.end",
            "step.start",
            "step.end",
            "assertion",
            "test.waits",
        }:
            continue
        assert e["run_id"] == run
        workers.add(e["worker"])
        assert len(workers) == 1
        identity = tuple(
            e[k]
            for k in (
                "worker",
                "project_id",
                "case_id",
                "variant_id",
                "attempt_id",
                "proof_id",
                "plan_digest",
                "test_digest",
                "policy_digest",
            )
        )
        if kind == "test.start":
            assert active is None and not stack and e["proof_id"] not in proofs
            proofs.add(e["proof_id"])
            active = identity
            previous = source = None
            items = []
            group = None
            continue
        assert active == identity
        if kind == "test.end":
            assert not stack
            if require_totals or group is not None:
                reconcile(group, items, measurements)
            active = None
            continue
        if kind == "test.waits":
            assert not stack and group is None
            group = e["by_op"]["expect_text"]
            assert isinstance(group, dict)
            continue
        assert group is None
        if kind == "assertion":
            if e.get("step") is not None:
                assert stack and stack[-1][0] == e["step"]
                stack[-1][1].append(e)
            continue
        step = e["step"]
        if kind == "step.start":
            key = (e["proof_id"], step)
            assert key not in seen and type(e["depth"]) is int and e["depth"] == len(stack)
            seen.add(key)
            if stack:
                children[e["proof_id"], stack[-1][0]] += 1
            if sync_step(e):
                assert (e["source_line"], e["depth"]) == SYNC[e["case_id"], e["variant_id"], step]
                assert e["target"] == "css='.banquet-connection'"
                assert e["intent"] == "expect 'Сохранено' at css='.banquet-connection'"
                assert e["weakenings"] == []
            stack.append((step, []))
            continue
        assert stack
        current, checks = stack.pop()
        assert current == step and type(e["depth"]) is int and e["depth"] == len(stack)
        assert type(e["children"]) is int and e["children"] == children[e["proof_id"], step]
        row = next(rows, None)
        assert row is not None
        row_seq, total, own, ops = row
        assert positive(row_seq) == seq and positive(own) <= positive(total)
        for calls, ns, errors in ops.values():
            assert positive(ns) <= own and type(errors) is int and 0 <= errors <= positive(calls)
        method = (e.get("operation") or {}).get("method")
        binding: tuple | None = None
        shape = None
        if sync_step(e):
            assert "operation" not in e and not checks and not e["children"] and e["status"] == "ok"
            assert set(ops) == {"send", "evaluate"}
            binding = (
                e["project_id"],
                e["plan_digest"],
                e["test_digest"],
                e["policy_digest"],
                "sync",
            )
        elif method == "expect_text":
            assert (
                e["status"] == "ok"
                and e["operation"]["dispatch"] == "returned"
                and e["children"] == 0
            )
            assert len(checks) == 1
            (check,) = checks
            assert check["oracle_kind"] == "ui" and check["outcome"] == "passed"
            assert all(
                isinstance(check[name], str) and check[name].strip()
                for name in ("claim_id", "assertion_id", "source")
            )
            expected = check["expected"]
            assert expected["exact"] is True and isinstance(expected["text"], str)
            assert isinstance(expected["target"], str) and expected["target"]
            shape = family(expected["target"])
            assert check["actual"]["target"] == expected["target"]
            assert check["actual"]["matched"] is True and check["diff"] is None
            expected_digest = sha256(json.dumps(expected, sort_keys=True).encode()).digest()
            binding = (
                e["project_id"],
                e["plan_digest"],
                e["test_digest"],
                e["policy_digest"],
                check["claim_id"],
                check["assertion_id"],
                check["source"],
                expected_digest,
            )
        if binding is not None:
            position = e["case_id"], e["variant_id"], step
            assert position not in result
            calls, ns, errors = ops["send"]
            assert calls == errors + 1
            result[position] = Wait(seq, Context(previous, source, binding, shape), calls, ns, own)
            items.append(result[position])
        # A wrapper's timer excludes its children. The clock gives an unordered
        # set of commands, never the order of operations inside that step.
        previous = step, method
        commands = tuple(sorted(ops.keys() - {"writer", "event", "json"}))
        if method or commands:
            actions = tuple(
                (name, ops[name][0], ops[name][2])
                for name in commands
                if name in {"click", "tap", "press", "fill", "goto", "reload"}
            )
            source = (step, method, () if method else commands, e["status"], actions)
    assert active is None and not stack and list(rows) == []
    return result


def series(suite, folder, *, measurements=None):
    events = suite / "runs" / folder.name / "run.jsonl"
    clocks = json.loads((folder / "step-clock.json").read_text(encoding="utf-8"))
    assert len(clocks) == 2450
    with events.open(encoding="utf-8") as file:
        steps = read_steps(
            map(json.loads, file),
            clocks,
            folder.name,
            require_totals=True,
            measurements=measurements,
        )
    assert SYNC.keys() <= steps.keys() and len(steps) == 475 + len(SYNC)
    assert Counter(w.context.family for w in steps.values() if w.context.family) == FAMILIES
    return steps


def align(reference, current):
    assert reference.keys() == current.keys()
    for k, item in reference.items():
        assert item.context == current[k].context, (
            "changed wait context",
            item.seq,
            current[k].seq,
        )


def history(suite, root):
    runs: list[dict[Position, Wait]] = []
    for name in ARCHIVES:
        steps = series(suite, root / name.removesuffix("-pairedcss") / name)
        if runs:
            align(runs[0], steps)
        runs.append(steps)
    baseline = {k: sum(old[k].calls > 1 for old in runs) for k in runs[0] if k not in SYNC}
    assert Counter(baseline.values()) == {6: 101, 0: 372, 1: 1, 2: 1}
    return runs, baseline


def cohorts(steps, baseline):
    assert set(baseline) == steps.keys() - SYNC.keys()
    groups: dict[str, list[Position]] = {"repeated": [], "single": [], "variable": []}
    for key, n in baseline.items():
        group = {6: "repeated", 0: "single"}.get(n, "variable")
        groups[group].append(key)
        if n == 6:
            groups.setdefault("repeated / " + steps[key].context.label, []).append(key)
        if label := steps[key].context.family:
            groups.setdefault("CSS / " + label, []).append(key)
            if n == 6 and steps[key].context.label == "click":
                groups.setdefault("CSS repeated after click / " + label, []).append(key)
    if extra := [k for k in steps if k in SYNC]:
        groups["sync only"] = extra
    return groups


def summarize(runs, baseline):
    for name, keys in cohorts(runs[0], baseline).items():
        rows = [run[k] for run in runs for k in keys]
        totals = [sum(run[k].send_ns for k in keys) / 1e6 for run in runs]
        print(
            name,
            len(keys),
            "steps / run",
            sum(r.calls - 1 for r in rows),
            "extra sends",
            round(sum(r.send_ns for r in rows) / 1e6, 3),
            "send ms",
            round(min(totals), 3),
            round(max(totals), 3),
            "min/max per run ms",
            round(median(r.send_ns for r in rows) / 1e6, 3),
            "median ms",
            round(sum(r.own_ns for r in rows) / 1e6, 3),
            "own ms",
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    summarize(*history(Path(sys.argv[1]), Path(sys.argv[2])))
