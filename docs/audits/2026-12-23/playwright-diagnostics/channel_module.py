"""Audit one or more fresh banquet module runs against the original full Chromium evidence."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from uuid import UUID

import close_compare
import module_compare as mc
from bundle_plugin import routes
from module_replay import inventory
from preparation_compare import period

from testence.evidence import read_serial_ledger
from testence.timing_aggregate import aggregate
from testence.variant_comparison import compare_all

MODE = "pairedcss"
SHELL = "chrome-headless-shell.exe"
FULL = "chrome.exe"


def launches(rows, owner):
    assert owner in (FULL, SHELL)
    assert rows == [
        {"executable": exe, "ports": int(index == 0)}
        for index, exe in enumerate([owner] + [SHELL] * 13)
    ]
    assert all(type(row["ports"]) is int for row in rows)


def paired(original, methods):
    assert original and len(methods) == len(original)
    totals = Counter()
    for (p, kind, s), (port, method, status) in zip(original, methods, strict=True):
        assert type(port) is type(status) is int
        assert (p, s) == (port, status)
        assert method in {"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"}
        assert kind == "other" or method == "POST"
        totals[port, method, status] += 1
    return totals


def traffic(root, folder):
    totals = Counter()
    for port in (15158, 15166, 15167):
        path = (root if port == 15158 else folder) / f"{port}.jsonl"
        extra = Path(str(path) + ".methods").read_text(encoding="utf-8").splitlines()
        totals.update(paired(routes(path, port), [json.loads(row) for row in extra]))
    print(folder.name, "traffic", sorted(totals.items()))
    return totals


def controls():
    sample = [[18058, "login", 204], [18058, "other", 200]]
    correct = [[18058, "POST", 204], [18058, "GET", 200]]
    assert sum(paired(sample, correct).values()) == 2
    owner = {"executable": FULL, "ports": 1}
    guest = {"executable": SHELL, "ports": 0}
    guests = [guest] * 13
    launches([owner, *guests], FULL)
    rejected = 0
    for func, args in [
        (paired, (sample, correct[::-1])),
        (paired, (sample, correct[1:])),
        (paired, (sample, [[18058, "GET", 204], correct[1]])),
        (paired, (sample, [correct[0], [18066, "GET", 200]])),
        (paired, (sample, [correct[0], [18058, "other", 200]])),
        (launches, ([owner, *guests], SHELL)),
        (launches, ([owner, *guests[:-1]], FULL)),
        (launches, ([owner, owner, *guests[1:]], FULL)),
        (launches, ([{**owner, "ports": True}, *guests], FULL)),
    ]:
        try:
            func(*args)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError("alteration accepted")
    print("observer controls", rejected)


def lifecycle(folder, events, owner):
    launches(mc.load(folder / "launches.json"), owner)
    assert not any(e.get("lifecycle_phase") == "close.deadline_exceeded" for e in events)
    rows = [
        (e["lifecycle_phase"], e["duration_ms"], e["ok"])
        for e in events
        if e.get("nested_in") == "browser.worker_close"
        and e.get("lifecycle_phase") in close_compare.STEPS
    ]
    node = Path(sys.executable).parents[1] / "Lib/site-packages/playwright/driver/node.exe"
    subprocess.run([node, Path(__file__).with_name("module_channels.mjs"), folder], check=True)
    trace = mc.load(folder / "node.json")
    host = mc.load(folder / "host.json")
    for (name, duration, ok), (op, ns, _, _) in zip(rows, host, strict=True):
        assert name == op and ok is True and 0 < duration <= ns / 1e6 + 0.051
    # module_channels verifies that the first process closes last.
    close_compare.split(trace[:1] + trace[-9:], host, browser_only=True)
    phases = Counter()
    counts = Counter()
    for row in events:
        phase = row.get("lifecycle_phase")
        if phase and row["kind"] == "note" and "duration_ms" in row:
            if phase == "auth" and "ok" not in row:
                continue
            assert row["ok"] is True
            counts[phase] += 1
            phases[phase] += row["duration_ms"]
    print("lifecycle counts", dict(counts))
    for phase in ("page.create", "context.create", "context.close", "context.fresh", "auth"):
        assert counts[phase] == 24
    return phases


def methods(events):
    summary = aggregate(events)
    assert not summary["issues"]
    assert summary["attempts"] == 24
    print("polling", summary["polling"])
    print("api", summary["api"])
    assert len(summary["operations"]) == len({r["name"] for r in summary["operations"]})
    counts = {r["name"]: r["n"] for r in summary["operations"]}
    print("counts", counts)
    assert sum(counts.values()) == 1944
    return (summary["polling"], counts), {"op." + r["name"]: r["ms"] for r in summary["operations"]}


def transcript(events):
    """Keep the operation tree and native calls. Number local UUIDs by first use."""
    keys = (
        "kind",
        "case_id",
        "variant_id",
        "step",
        "depth",
        "intent",
        "target",
        "weakenings",
        "source_line",
        "status",
        "children",
        "operation",
    )
    contexts = {}
    rows = []
    counts = Counter()
    for event in events:
        kind = event["kind"]
        if kind not in {"step.start", "step.end", "native.used"}:
            continue
        counts[kind] += 1
        row = {key: event[key] for key in keys if key in event}
        op = row.get("operation")
        if op and "browser_context" in op:
            token = op["browser_context"]
            uid = UUID(token)
            assert uid.version == 4 and uid.hex == token
            row["operation"] = {**op, "browser_context": contexts.setdefault(token, len(contexts))}
        rows.append(row)
    assert counts == {"step.start": 2450, "step.end": 2450, "native.used": 236}
    return json.dumps(rows, sort_keys=True, allow_nan=False)


def transcript_controls(events, expected):
    edits = 0
    for kind, field, value in (
        ("native.used", "intent", "altered"),
        ("step.start", "target", "altered"),
        ("step.start", "weakenings", ["altered"]),
        ("step.end", "children", -1),
        ("step.end", "status", "altered"),
    ):
        index = next(i for i, e in enumerate(events) if e["kind"] == kind)
        changed = events.copy()
        changed[index] = {**events[index], field: value}
        assert transcript(changed) != expected
        edits += 1
    index = next(i for i, e in enumerate(events) if "browser_context" in (e.get("operation") or {}))
    changed = events.copy()
    changed[index] = {
        **events[index],
        "operation": {
            **events[index]["operation"],
            "browser_context": "00000000000040008000000000000001",
        },
    }
    assert transcript(changed) != expected
    print("transcript controls", edits + 1)


def network(events):
    rows = [r for r in events if r["kind"] == "net"]
    assert len(rows) == len({r["case_id"] for r in rows}) == 24
    reads = [item for row in rows for item in row["reads"]]
    assert all(
        r["method"] == "GET" and r["status"] == 200 and type(r["n"]) is int and r["n"] >= 1
        for r in reads
    )
    total = sum(r["n"] for r in reads)
    changes = Counter(
        (row["case_id"], r["method"], r["status"]) for row in rows for r in row["mutations"]
    )
    print(
        "browser reads",
        total,
        "additional within group",
        total - len(reads),
        "writes",
        changes.total(),
    )
    return changes


def oracles(events):
    rows = [
        (e["case_id"], e["oracle_kind"], e["name"], e["ok"])
        for e in events
        if e["kind"] == "oracle"
    ]
    assert len(rows) == 408
    return rows


def bundles(root):
    return [
        (v["profile"], v["files"])
        for v in (mc.load(root / (key + ".json")) for key in ("bundle", "private"))
    ]


def compare(suite, ref, name):
    delta = compare_all(suite / "runs" / ref, suite / "runs" / name)
    assert not delta["changed"] and delta["variants"]["preserved"]
    assert delta["variants"]["current_outcomes"] == {"passed": 20, "failed": 4}
    for side, run in (("baseline", ref), ("current", name)):
        assert delta["assertions"][side] == dict(
            run_id=run, variants=24, failed=4, required=1063, observed=1063
        )


def main(suite, z, tags, *, typed_hidden=False):
    if not __debug__:
        raise RuntimeError("The audit requires Python assertions")
    assert tags and len(set(tags)) == len(tags)
    sys.path.append(str(suite))
    import preflight

    controls()
    plans = inventory(suite)
    config = preflight.readiness_config(suite)
    historic, original = mc.ledger(suite, "nd058-476", plans, historical=True)
    mc.controls(historic, mc.values(original))
    ref = z / "s8295-i"
    reference = ref.name + "-" + MODE
    base, _, _, writes, steps, observed = mc.audit(suite, ref, plans, MODE)
    mc.same(historic, base, historical=True)
    assert not mc.changed_values(mc.values(original), observed)
    baseline = list(read_serial_ledger(suite / "runs" / reference))
    profile = methods(baseline)[0]
    mutations = network(baseline)
    script = transcript(baseline)
    transcript_controls(baseline, script)
    if typed_hidden:
        from hidden_contract import expected_view

        expected = expected_view(baseline)
        steps = mc.operations(expected, typed_hidden=True)
        script = transcript(expected)
    checks = period(ref / reference, plans, config)
    series = {FULL: [], SHELL: []}
    first = None
    for tag in tags:
        arm, label = tag.split(":")
        owner = {"full": FULL, "shell": SHELL}[arm]
        root = z / ("s8295-ch" + label)
        folder = root / (root.name + "-" + MODE)
        print("checking", tag, folder.name)
        assert bundles(root) == bundles(ref)
        cases, times, _, traffic_writes, operations, actual = mc.audit(
            suite, root, plans, MODE, typed_hidden=typed_hidden
        )
        assert mc.load(folder / "prepare-time.json")["workers"] == 2
        assert period(folder, plans, config) == checks
        mc.same(base, cases)
        changes = mc.changed_values(observed, actual)
        print("changed values", sorted(k[-1] for k in changes)[:25])
        assert not changes
        assert writes == traffic_writes and not mc.different_steps(steps, operations)
        compare(suite, reference, folder.name)
        events = list(read_serial_ledger(suite / "runs" / folder.name))
        assert oracles(baseline) == oracles(events)
        assert transcript(events) == script
        assert network(events) == mutations
        counts, ops = methods(events)
        assert counts == profile
        times.update(ops)
        times.update(lifecycle(folder, events, owner))
        current = traffic(root, folder)
        if first is None:
            first = current
        if current != first:
            print("proxy delta vs first", dict(current - first), dict(first - current))
            assert all(k[1] == "GET" and k[2] == 200 for k in (current - first) + (first - current))
        series[owner].append(times)
        print("matched", folder.name)
    if len(series[FULL]) == len(series[SHELL]):
        for key in series[FULL][0]:
            a, b = ([row[key] for row in samples] for samples in series.values())

            def gain(x, y):
                return round(100 * (1 - y / x), 2) if x else None

            print(
                key,
                [round(n, 1) for n in a],
                [round(n, 1) for n in b],
                "median",
                round(median(a), 1),
                round(median(b), 1),
                gain(median(a), median(b)),
                "total",
                gain(sum(a), sum(b)),
            )


if __name__ == "__main__":
    tags = sys.argv[3:]
    typed = tags[:1] == ["--typed-hidden"]
    main(
        Path(sys.argv[1]).resolve(),
        Path(sys.argv[2]).resolve(),
        tags[1:] if typed else tags,
        typed_hidden=typed,
    )
