"""Locate long renderer tasks even when they fall between two read loops."""

import json
import sys
from pathlib import Path
from statistics import median

from navigation import PAIRS, N


def inspect(root, receipt):
    label = receipt["label"]

    def read(suffix):
        return json.loads((root / (label + suffix + ".json")).read_bytes())

    raw = read("-spans")
    calls = read("-node")["calls"]
    docs = [json.loads(line) for line in (root / (label + ".jsonl")).read_text().splitlines()]
    rows = read("-analysis")
    assert len(docs) == N * 2 and len(rows) == len(docs) * 66 == receipt["reads"]
    assert sum(r["wire"] >= 100 or r["error"] for r in rows) == len(receipt["slow"])
    bounds = []
    for i, doc in enumerate(docs):
        ((_, _, t),) = raw["marks"][f"lab58-{i}-a"]
        shift = t - doc["state"]["startMark"]
        local = rows[i * 66 : i * 66 + 66]
        bounds.append(
            (
                max(r["sent"] - r["begin"] for r in local) - shift - 0.5,
                min(r["reply"] - r["end"] for r in local) - shift + 0.5,
            )
        )
    # One driver per process. Require a common clock interval for all documents.
    lo = max(x for x, y in bounds)
    hi = min(y for x, y in bounds)
    assert lo <= hi
    nav = [b - a for _, m, a, b in calls if m == "goto"]
    assert len(nav) == len(docs)
    print(
        label,
        "process",
        round(receipt["process_s"], 3),
        "goto",
        round(median(nav), 2),
        round(max(nav), 2),
        "66",
        *[round(median(d["duration"] for d in docs if d["size"] == n), 2) for n in (3, 1000)],
        "uncertainty",
        round(hi - lo, 2),
    )
    hits = []
    for _, _, t, duration, cpu, kind in raw["events"]:
        if not kind.endswith(" widget_base.cc Shutdown") or duration < 100:
            continue
        overlap = []
        for key, method, a, b in calls:
            ms = min(b, t + duration + lo) - max(a, t + hi)
            if ms >= 5:
                overlap.append((key, method, round(b - a, 2), round(ms, 2)))
        hits.append([duration, cpu, overlap])
        print("shutdown", round(duration, 2), round(cpu, 2), overlap)
    return hits


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    summary = json.loads((root / "summary.json").read_bytes())
    assert len(summary) == PAIRS * 2
    result = {r["label"]: inspect(root, r) for r in summary}
    assert len(result) == PAIRS * 2
    (root / "tasks.json").write_text(json.dumps(result, indent=2))
    assert all(r["ok"] for r in summary)
