"""Check every case and partition the controller and worker starts separately."""

import json
import sys
from pathlib import Path
from statistics import median

from measure import ARMS, PAIRS
from results71 import cell
from wall import stamp


def read(path):
    return json.loads(path.read_bytes())


def marks(ledger):
    with ledger.open("rb") as stream:
        first = json.loads(next(stream))
        assert first["kind"] == "run.start"
        if ledger.name == "run.jsonl":
            return stamp(first), None, None
        begin, end, case = [json.loads(next(stream)) for _ in range(3)]
    assert [r["kind"] for r in (begin, end, case)] == [
        "collection.start",
        "collection.end",
        "test.start",
    ]
    assert end["selected"] == 32 and not end["deselected"] and not end["errors"]
    return stamp(first), stamp(end), stamp(case)


def phases(folder, name, origin, start, worker):
    probe = read(folder / f"clock-{name}.json")
    t = {k: v / 1e6 for k, v in probe["times"].items()}
    assert start - 1 <= t["started"] and t["session"] <= start + 1
    keys = [
        "site",
        "plugin",
        "deps",
        "imports",
        "loaded",
        "configure",
        "configured",
        "session",
        "started",
    ]
    if worker:
        keys += ["modify", "modified", "emit"]
    assert list(t) == keys and list(t.values()) == sorted(t.values())
    if not worker:
        assert origin <= t["site"] and not probe["plans"]
    else:
        assert not probe["nodes"] and len(probe["plans"]) == 32
    spans = {f"{a}-{b}": round(t[b] - t[a], 3) for a, b in zip(keys, keys[1:])}
    if worker:
        assert t["site"] <= origin <= t["plugin"]
        spans["site-node"] = round(origin - t["site"], 3)
        spans["node-plugin"] = round(t["plugin"] - origin, 3)
        spans["plans"] = round(sum(probe["plans"]) / 1e6, 3)
        assert spans["plans"] <= spans["modify-modified"] + 0.1
    else:
        spans["process-site"] = round(t["site"] - origin, 3)
    spans["plugin-loaded"] = round(t["loaded"] - t["plugin"], 3)
    return spans


def scan(root, label, measured):
    folder = root / label
    identity, clock, steps = cell(root, label)
    assert len(steps) == 32
    origin = clock["start_utc_ns"] / 1e6
    logs = folder / "runs" / f"session-{label}"
    main = marks(logs / "run.jsonl")[0]
    workers = {f"gw{i}": marks(logs / f"run-gw{i}.jsonl") for i in range(4)}
    first = min(t[0] for t in workers.values())
    last = max(t[0] for t in workers.values())
    case = min(t[2] for t in workers.values())
    row = dict(
        controller=main - origin,
        first=first - main,
        spread=last - first,
        collection=case - last,
        setup=case - origin,
        pytest=clock["pytest_ms"],
        through=clock["through_ci_ms"],
    )
    if measured:
        owner = phases(folder, "main", origin, main, False)
        nodes = read(folder / "clock-main.json")["nodes"]
        assert nodes.keys() == workers.keys()
        procs = {
            name: phases(folder, name, nodes[name] / 1e6, t[0], True) for name, t in workers.items()
        }
        owner["main-node0"] = round(nodes["gw0"] / 1e6 - main, 3)
        owner["node0-node3"] = round((nodes["gw3"] - nodes["gw0"]) / 1e6, 3)
    else:
        assert not list(folder.glob("clock-*.json"))
        owner = procs = None
    return identity, dict(row=row, owner=owner, workers=procs)


def summary(rows):
    for key in rows[0]:
        vals = [row[key] for row in rows]
        print(key, *(round(x, 3) for x in (min(vals), median(vals), max(vals))))


def main(root):
    data = {}
    reference = None
    deltas = []
    for i in range(PAIRS):
        pair = []
        for arm in ARMS:
            name = f"p{i}-{arm}"
            identity, data[name] = scan(root, name, arm == "probe")
            if reference is None:
                reference = identity
            assert reference == identity
            pair.append(data[name]["row"])
        a, b = pair
        delta = {k: round(b[k] - a[k], 3) for k in a}
        deltas.append(delta)
        print(i, delta)
    with (root / "summary.json").open("w") as out:
        json.dump(dict(identity=reference, data=data, deltas=deltas), out)
    print("base")
    summary([v["row"] for v in data.values() if not v["owner"]])
    print("delta")
    summary(deltas)
    print("controller")
    summary([v["owner"] for v in data.values() if v["owner"]])
    print("workers")
    summary([w for v in data.values() if v["workers"] for w in v["workers"].values()])


if __name__ == "__main__":
    assert __debug__
    main(Path(sys.argv[1]))
