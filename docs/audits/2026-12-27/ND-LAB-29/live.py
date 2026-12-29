"""Interleave real saves on one browser and fold a separate set of shards per arm."""

import json
import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from bench import FingerprintStore, baseline, prepare

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-26"))
import compare  # noqa: E402
import receipts  # noqa: E402

browser = compare.browser
cycle = browser.cycle


def measure(root, size, reverse):
    old = baseline(root)
    path = root / f"live{size}-{reverse}"
    path.mkdir(exist_ok=False)
    stores = []
    counts = [0, 0]
    workers = 4 if size == 100 else 2
    seed = prepare(1000)
    setup = []
    for index, factory in enumerate((old, FingerprintStore)):
        fp = path / f"fp{index}.json"
        fp.write_text(
            json.dumps(seed, ensure_ascii=False, sort_keys=True, indent=1),
            encoding="utf-8",
            newline="\n",
        )
        start = perf_counter_ns()
        stores.append([factory(fp, worker=f"gw{i}") for i in range(workers)])
        setup.append((perf_counter_ns() - start) / 1e6)
    run = cycle.run

    def timed(context, direction, i, arm, fault):
        index = arm ^ reverse
        owner = counts[index] % workers
        counts[index] += 1
        amended = (*context[:2], stores[index][owner], *context[3:])
        row = run(amended, direction, i, arm, fault)
        row.update(variant=index, owner=owner)
        return row

    output = path / "saves"
    with patch.object(cycle, "run", timed):
        browser.measure(output, (browser.rules._ORDINARY_FIELDS,) * 2, size, False)
    receipts.challenge(output)
    rows = cycle.lines(output / "cycles.jsonl")
    log = cycle.lines(output / "source/run.jsonl")
    lookup = {r["case"]: r for r in rows}
    assert counts == [24, 24]
    starts = {(e["test"], e["step"]): e for e in log if e["kind"] == "step.start"}
    for index in (reverse, 1 - reverse):
        expected = seed.copy()
        for e in log:
            if (
                e["kind"] != "step.end"
                or lookup[e["test"]]["variant"] != index
                or not e.get("fingerprint")
            ):
                continue
            start = starts[e["test"], e["step"]]
            key = FingerprintStore.key(e["test"], start["intent"])
            assert key not in expected
            expected[key] = {"target": start["target"], "fingerprint": e["fingerprint"]}
        assert len(expected) == 1000 + 24 * 34 - 1
        start = perf_counter_ns()
        for store in stores[index]:
            store.flush()
        saved = perf_counter_ns()
        volume = sum(s.write_path.stat().st_size for s in stores[index])
        fp = stores[index][0].path
        before = perf_counter_ns()
        merged = (old, FingerprintStore)[index](fp, worker="")
        merged.record("fold", "finish", "done", {"text": "done"})
        merged.flush()
        end = perf_counter_ns()
        expected["fold::finish"] = {"target": "done", "fingerprint": {"text": "done"}}
        actual = json.loads(fp.read_text(encoding="utf-8"))
        assert actual == expected
        assert not any(s.write_path.exists() for s in stores[index])
        total = sum(r["cycle"] for r in rows if r["variant"] == index)
        flush = (saved - start) / 1e6
        fold = (end - before) / 1e6
        print(
            "store",
            size,
            reverse,
            index,
            len(expected),
            volume,
            "open/flush/fold/24 saves/sum",
            [
                round(x, 3)
                for x in (setup[index], flush, fold, total, total + setup[index] + flush + fold)
            ],
        )
    arms = [
        [r for r in rows if r["variant"] == n and r["i"] >= 0 and r["fault"] == "ok"]
        for n in (0, 1)
    ]
    pairs = list(zip(*arms, strict=True))
    assert len(pairs) == 20 and all(
        (a["i"], a["direction"], a["owner"]) == (b["i"], b["direction"], b["owner"])
        for a, b in pairs
    )
    compare.stats("save", [(a["cycle"], b["cycle"]) for a, b in pairs])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    size, reverse = map(int, sys.argv[2:])
    assert size in (2, 100) and reverse in (0, 1)
    measure(root, size, reverse)
