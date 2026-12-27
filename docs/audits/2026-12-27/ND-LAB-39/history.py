"""Check POST timing by position in the complete single-size matrices."""

import json
import sys
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def rows(path):
    net = load(path / "network.json")
    cases = [json.loads(line) for line in (path / "cycles.jsonl").read_bytes().splitlines()]
    assert len(cases) == 48 and len(net) == 96
    for i, (row, doc, post) in enumerate(zip(cases, net[::2], net[1::2], strict=True)):
        assert doc["name"] == post["name"] == row["case"]
        assert doc["verb"] == "GET" and post["verb"] == "POST"
        assert doc["end"] < post["start"] and post["headers"] >= post["sent"] >= 0
        assert (row["fault"] == "ok" and row["i"] >= 0) == (4 <= i < 44)
        if 4 <= i < 44:
            yield row | dict(slot=i % 4 + 1, wait=post["headers"] - post["sent"])


def counts(batch):
    assert len(batch) % 4 == 0
    return [sum(r["wait"] >= 300 and r["slot"] == k for r in batch) for k in range(1, 5)]


def history(outputs):
    all_rows = []
    for lab, modes in (
        ("36", ("pair", "close", "pad")),
        ("37/fresh", ("html", "base")),
        ("38", ("html", "base")),
    ):
        for mode in modes:
            for n in (2, 100) if mode in ("pair", "close") else (100,) if mode == "base" else (2,):
                batch = []
                for reverse in (0, 1):
                    path = outputs / f"nd-lab{lab}" / mode / f"aa{n}-{reverse}Wire"
                    current = list(rows(path))
                    assert all(r["n"] == n and r["variant"] == r["arm"] ^ reverse for r in current)
                    batch.extend(current)
                print(
                    lab,
                    mode,
                    n,
                    counts(batch),
                    [counts([r for r in batch if r["variant"] == v]) for v in (0, 1)],
                )
                all_rows.extend(batch)
    assert len(all_rows) == 720
    for n in (2, 100):
        sample = [r for r in all_rows if r["n"] == n]
        print("all", n, len(sample), counts(sample))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    history(Path(sys.argv[1]))
