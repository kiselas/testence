"""Decompose the first response body call per worker in a dedicated diagnostic run."""

import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median

import review86
import series86


def collect(source, root, count):
    root.mkdir()
    meter = Path(__file__).with_name("meter86.cjs").resolve().as_posix()
    for i in range(count):
        dest = root / f"d{i}"
        env = dict(os.environ, PYTHONPATH=str(source / "src"), LAB86=str(dest))
        env["NODE_OPTIONS"] = env.get("NODE_OPTIONS", "") + f' --require="{meter}"'
        with dest.with_suffix(".log").open("x") as log:
            subprocess.run(
                [sys.executable, "-B", series86.__file__, str(dest), "child", str(source), "base"],
                env=env,
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=300,
            )
        print(dest.name, flush=True)


def check(root, count):
    rows = []
    reference = None
    for i in range(count):
        dest = root / f"d{i}"
        stamp, timing, costs = review86.review83.inspect(dest, "valid", True)
        if reference is None:
            reference = stamp
        assert stamp == reference and len(costs) == 4 and not timing["workload"]["issues"]
        metrics = review86.analyze(dest)
        ledger = dest / "runs" / f"fresh-d{i}"
        for index in range(4):
            worker = f"gw{index}"
            with (ledger / f"run-{worker}.jsonl").open(encoding="utf-8") as handle:
                events = [json.loads(line) for line in handle]
            (start,) = [row for row in events if row["kind"] == "test.start"]
            variant = start["test"].split("[")[-1][:-1]
            data = review86.read(dest / f"{worker}.json")
            (post,) = data["posts"]
            body, form = data["bodies"]
            assert not body["error"] and not form["error"] and not post["error"]
            assert post["request"] <= post["receive"] <= post["done"] <= post["cdpStart"]
            assert (
                body["start"] <= post["cdpStart"] <= post["cdpEnd"] <= body["end"] <= form["start"]
            )
            text = metrics[variant]["text"]
            elapsed = body["end"] - body["start"]
            rows.append(
                dict(
                    case=variant,
                    worker=worker,
                    index=i,
                    text=text,
                    driver=elapsed,
                    external=text - elapsed,
                    stamped=(post["finishedStamp"] - post["receivedStamp"]) * 1000,
                    dispatched=post["done"] - post["receive"],
                    until_done=max(0, post["done"] - body["start"]),
                    before_cdp=post["cdpStart"] - max(post["done"], body["start"]),
                    cdp=post["cdpEnd"] - post["cdpStart"],
                    after_cdp=body["end"] - post["cdpEnd"],
                )
            )
    for key in list(rows[0])[3:]:
        data = [item[key] for item in rows]
        print(key, *[round(v, 3) for v in (min(data), median(data), max(data))])
    (root / "breakdown.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    count = int(sys.argv[2])
    if len(sys.argv) > 3:
        collect(Path(sys.argv[3]).resolve(), root, count)
    check(root, count)
