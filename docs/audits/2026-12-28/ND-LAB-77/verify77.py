"""Audit the scope comparison, including the actual UI target and the plan boundary."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from scope77 import ACTION, ARMS, SUFFIX
from trace77 import base, orders, results71, stats

BUTTON = dict(
    tag="button", role="button", ariaLabel=None, testid=None, text="Save", id="submit", classes=[]
)


def check_plans(folder, i, arms):
    a, b = (folder / f"p{i}-{arm}" for arm in arms)
    panel = arms != ARMS
    assert (folder / f"{a.name}.form.json").read_bytes() == (
        folder / f"{b.name}.form.json"
    ).read_bytes()
    doc = base.read(b / "plan.json")
    assert len(doc["x-testence-ui"]) == 6
    for rule in doc["x-testence-ui"].values():
        fill, click = rule["actions"]
        assert click == dict(method="click", target=ACTION + SUFFIX)
        if not panel:
            click["target"] = ACTION
    assert doc == base.read(a / "plan.json")
    code = (b / "test_save.py").read_text(encoding="utf-8")
    assert code.count('within=Target("css","#checkout")') == 1
    if not panel:
        code = code.replace(',within=Target("css","#checkout")', "")
    assert code == (a / "test_save.py").read_text(encoding="utf-8")
    for path in (a, b):
        for events in base.attempts(path / "runs" / f"session-{path.name}"):
            s, e = [
                r
                for r in events
                if r.get("step") == "s4" and r["kind"] in ("step.start", "step.end")
            ]
            assert s["target"] == ACTION + (SUFFIX if panel or path == b else "")
            assert e["fingerprint"] == BUTTON


def mutate(path):
    plan = results71.load_plan(path / "plan.json")
    log = path / "runs" / f"session-{path.name}" / "run-gw0.jsonl"
    events = list(map(json.loads, log.read_bytes().splitlines()))
    results71.mutate(events, plan)
    copy = deepcopy(events)
    start = next(e for e in copy if e["kind"] == "step.start" and e["step"] == "s4")
    start["target"] = ACTION if start["target"] != ACTION else ACTION + SUFFIX
    errors = results71.ui_plan_errors(results71.LoadedRun.from_events(copy), plan)
    assert sum("missing ordered UI action click" in e for e in errors) == 6, errors
    print(path.name, "switched scope", len(errors))


def analyze(folder, refs):
    data = base.read(folder / "times.json")
    table = data["results"]
    pairs = len(table) // 2
    arms = ("base", "candidate") if folder.name.endswith("-ab") else ARMS
    assert pairs == (4 if folder.name.startswith("stock") else 2)
    assert set(table) == {f"p{i}-{arm}" for i in range(pairs) for arm in arms}
    assert data["identities"][arms[0]][2:] == data["identities"][arms[1]][2:]
    if arms != ARMS:
        assert data["identities"]["base"] == data["identities"]["candidate"] == refs["panel"]
    for i in range(pairs):
        check_plans(folder, i, arms)
    print(folder.name, pairs)
    for arm in arms:
        stamp = data["identities"][arm]
        assert refs.setdefault(arm, stamp) == stamp
        names = [f"p{i}-{arm}" for i in range(pairs)]
        rows = []
        for name in names:
            batch = list(orders(folder, name, stamp))
            assert len(batch) == 32
            table[name]["s4"] = median(r["steps"][3] for r in batch)
            table[name]["s5"] = median(r["steps"][4] for r in batch)
            table[name]["s45"] = median(sum(r["steps"][3:5]) for r in batch)
            table[name]["attempt"] = median(r["attempt"] for r in batch)
            table[name]["all"] = median(sum(r["steps"]) for r in batch)
            rows.extend(batch)
        print(arm, "s4", stats([r["steps"][3] for r in rows]))
        if "click" in rows[0]:
            assert all(r["click"]["isolated"] == (arm in ("page", "candidate")) for r in rows)
            for key in (
                "isolated",
                "query",
                "cdp",
                "diagnostic",
                "second",
                "rpc",
                "outside",
                "frame",
                "tick",
                "timer",
            ):
                print(arm, key, stats([r["click"][key] for r in rows]))
            print(arm, "slowest", max(rows, key=lambda r: r["click"]["rpc"]))
        for key in ("s4", "s5", "s45", "attempt", "all", "pytest", "through", "process"):
            vals = [table[n][key] for n in names]
            changes = [v - table[f"p{i}-{arms[0]}"][key] for i, v in enumerate(vals)]
            print(
                arm,
                key,
                round(median(vals), 3),
                round(median(changes), 3),
                [round(v, 1) for v in changes],
            )
        (folder / f"{arm}.json").write_text(json.dumps(rows))
        if folder.name.startswith("stock"):
            mutate(folder / names[0])


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    refs = {}
    for folder in sys.argv[2:]:
        analyze(root / folder, refs)
