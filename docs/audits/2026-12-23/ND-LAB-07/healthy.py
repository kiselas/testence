"""Paired connect-only option cost with every loopback HTTP check succeeding."""

import argparse
import json
import runpy
import tempfile
from itertools import permutations
from pathlib import Path
from statistics import median, quantiles


def main(output):
    probe = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB/prepare.py"))
    orders = list(permutations((0, 250, 500)))
    reference = None
    samples = {1: [], 2: []}
    with tempfile.TemporaryDirectory() as tmp, output.open("x", encoding="utf-8") as file:
        root = Path(tmp)
        (root / "plan.json").write_text(json.dumps(probe["PLAN"]), encoding="utf-8")
        for i in range(-1, 12):
            for workers in (1, 2) if i % 2 else (2, 1):
                row = {}
                for cap in orders[i % 6]:
                    result = probe["run"](root, "ready", workers, cap)
                    assert result["hits"] == result["attempts"] == 26
                    assert result["connect"] == [(cap or 5000) / 1000]
                    if reference is None:
                        reference = result["report"]
                    assert result["report"] == reference
                    print(json.dumps(dict(pair=i, **result)), file=file, flush=True)
                    row[cap] = result["checks"]
                if i >= 0:
                    samples[workers].append(row)
    for workers, rows in samples.items():
        for cap in (0, 250, 500):
            values = [r[cap] for r in rows]
            paired = [r[cap] - r[0] for r in rows]
            print(
                json.dumps(
                    dict(
                        workers=workers,
                        cap=cap,
                        n=len(rows),
                        median=median(values),
                        p95=quantiles(values, n=20, method="inclusive")[-1],
                        median_delta=median(paired),
                        slower=sum(x > 0 for x in paired),
                    )
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
