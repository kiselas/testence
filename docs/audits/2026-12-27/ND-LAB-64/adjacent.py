"""Paired click and exact-field times from the checked ND-LAB-64 summary."""

import json
import sys
from pathlib import Path
from statistics import median


def main(root):
    data = json.loads((root / "summary.json").read_bytes())["rows"]
    assert len(data["old"]) == len(data["new"]) == 192
    pairs = []
    for a, b in zip(data["old"], data["new"], strict=True):
        assert a["number"] == b["number"] and a["variant"] == b["variant"]
        pairs.append((a["worker"] == b["worker"], b["click"] - a["click"], b["ms"] - a["ms"]))
    for label in (None, True, False):
        subset = [(c, v) for same, c, v in pairs if label is None or same == label]
        if subset:
            print(
                "same worker",
                label,
                "n",
                len(subset),
                "opposite",
                sum(c * v < 0 for c, v in subset),
            )
            for metric, values in (
                ("click", [c for c, v in subset]),
                ("field", [v for c, v in subset]),
                ("both", [c + v for c, v in subset]),
            ):
                print(metric, "median", round(median(values), 3), "total", round(sum(values), 3))
    for label, rows in data.items():
        durations = [r["ms"] + r["click"] for r in rows]
        print(label, "median", round(median(durations), 3), "p95", round(sorted(durations)[182], 3))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
