"""Rotate fresh evidence_scale processes. Keep all post-warmup observations."""

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path


def compare(out, old, new, rounds, reverse=False):
    out.mkdir()
    modes = ("none", "shared", "rotating")
    values = {mode: {"old": [], "new": []} for mode in modes}
    digests = {}
    with (out / "summary.jsonl").open("x", encoding="utf-8") as log:
        for i in range(-1, rounds):
            for mode in modes[i % 3 :] + modes[: i % 3]:
                old_first = (i % 2 == 0) != reverse
                for label in ("old", "new") if old_first else ("new", "old"):
                    source = old if label == "old" else new
                    target = out / f"{i}-{mode}-{label}"
                    result = subprocess.run(
                        [
                            sys.executable,
                            "bench/evidence_scale.py",
                            "--source",
                            str(source),
                            "--out",
                            str(target),
                            "--mode",
                            mode,
                            "--workers",
                            "4",
                            "--cases",
                            "1000",
                            "--steps",
                            "10",
                        ],
                        check=True,
                        timeout=180,
                        env={**os.environ, "PYTHONPATH": str(source)},
                        capture_output=True,
                        text=True,
                    )
                    row = json.loads(result.stdout)
                    assert row["mode"] == mode and row["events"] == (
                        22000 if mode == "none" else 23000
                    )
                    assert len(list((target / "scale").glob("run-*.jsonl"))) == 4
                    assert digests.setdefault(mode, row["sha256"]) == row["sha256"]
                    log.write(json.dumps(dict(pair=i, arm=label, **row)) + "\n")
                    log.flush()
                    if i >= 0:
                        values[mode][label].append(row["seconds"])
            print("round", i, flush=True)
    for mode in modes:
        a, b = values[mode]["old"], values[mode]["new"]
        diff = [x - y for x, y in zip(a, b, strict=True)]
        print(
            mode,
            statistics.median(a),
            statistics.median(b),
            round(100 * sum(diff) / sum(a), 3),
            round(statistics.median(diff), 4),
            sum(x > 0 for x in diff),
            digests[mode],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    compare(args.out.resolve(), args.old.resolve(), args.new.resolve(), args.rounds, args.reverse)
