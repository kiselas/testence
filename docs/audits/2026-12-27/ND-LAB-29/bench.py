"""Two worker snapshots and a serial fold, replayed in both orders without parallel load."""

import importlib.util
import json
import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from testence.fingerprints import FingerprintStore


def baseline(root):
    spec = importlib.util.spec_from_file_location("lab29_old", root / "base.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FingerprintStore


def item(n, stage):
    test = f"unit.py::case[{n}]"
    target = f"css='#item{n}'"
    fp = dict(
        tag="div",
        role=None,
        ariaLabel=None,
        testid=None,
        text=f"Строка {n} {stage}",
        id=f"item{n}",
        classes=["unit"],
    )
    return test, target, fp


def row(n, stage):
    case, target, fp = item(n, stage)
    return case + "::save", {"target": target, "fingerprint": fp}


def prepare(size):
    return dict(row(n, 0) for n in range(size))


def run(path, store, seed, w, moved, reverse):
    path.parent.mkdir(exist_ok=False)
    path.write_text(
        json.dumps(seed, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
        newline="\n",
    )
    expected = seed.copy()
    inputs = []
    for stage in (1, 2):
        origin = (stage - 1) * 48 if moved else len(seed) + (stage - 1) * 96
        group = []
        for n in range(origin, origin + 96):
            who = (n + stage - 1) % w
            group.append((who, *item(n, stage)))
            key, value = row(n, stage)
            expected[key] = value
        inputs.append(group)
    key, value = row(len(seed) + 999, 3)
    expected[key] = value
    final = item(len(seed) + 999, 3)
    start = perf_counter_ns()
    load = record = flush = 0
    for group in inputs:
        before = perf_counter_ns()
        workers = [store(path, worker=f"gw{i}") for i in range(w)]
        loaded = perf_counter_ns()
        for owner, test, target, fp in group:
            workers[owner].record(test, "save", target, fp)
        updated = perf_counter_ns()
        for worker in workers[::-1] if reverse else workers:
            worker.flush()
        saved = perf_counter_ns()
        load += loaded - before
        record += updated - loaded
        flush += saved - updated
    outside = perf_counter_ns()
    files = [s.write_path for s in workers]
    volume = sum(p.stat().st_size for p in files)
    before = perf_counter_ns()
    serial = store(path, worker="")
    serial.record(final[0], "save", final[1], final[2])
    serial.flush()
    end = perf_counter_ns()
    assert not any(p.exists() for p in files)
    actual = json.loads(path.read_text(encoding="utf-8"))
    assert actual.keys() == expected.keys()
    wrong = sum(actual[k] != value for k, value in expected.items())
    if not moved or store is FingerprintStore:
        assert actual == expected
    else:
        assert wrong > 0
    return dict(
        load=load / 1e6,
        record=record / 1e6,
        flush=flush / 1e6,
        fold=(end - before) / 1e6,
        cycle=(end - before + outside - start) / 1e6,
        volume=volume,
        wrong=wrong,
    )


def report(rows):
    for w in (2, 4):
        for moved in (False, True):
            subset = [r for r in rows if r["workers"] == w and r["moved"] == moved and r["i"] >= 0]
            print(w, moved, "pairs", len(subset))
            for k in ("load", "record", "flush", "fold", "cycle", "volume", "wrong"):
                a, b = [[r[arm][k] for r in subset] for arm in ("old", "new")]
                print(
                    k,
                    [
                        [
                            round(x, 3)
                            for x in (median(t), quantiles(t, n=20, method="inclusive")[-1], sum(t))
                        ]
                        for t in (a, b)
                    ],
                    "delta %",
                    round(100 * (sum(b) / sum(a) - 1), 3) if sum(a) else "-",
                    "faster",
                    sum(y < x for x, y in zip(a, b, strict=True)),
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    old = baseline(root)
    dest = root / sys.argv[2]
    dest.mkdir(exist_ok=False)
    seed = prepare(int(sys.argv[3]))
    rows = []
    with (dest / "pairs.jsonl").open("x", encoding="utf-8") as output:
        for i in range(-1, int(sys.argv[4])):
            for w in (2, 4):
                for moved in (False, True):
                    pair = dict(workers=w, moved=moved, i=i)
                    for arm in ("old", "new")[:: (-1 if i % 2 else 1)]:
                        path = dest / f"{i}-{w}-{int(moved)}-{arm}" / "fp.json"
                        pair[arm] = run(
                            path,
                            old if arm == "old" else FingerprintStore,
                            seed,
                            w,
                            moved,
                            bool(i % 4 >= 2),
                        )
                    rows.append(pair)
                    print(json.dumps(pair), file=output, flush=True)
    report(rows)
