"""Recheck both six-pair runs and summarize batch times without dropping outliers."""

import json
import runpy
import sys
from pathlib import Path
from statistics import median


def measure(folder):
    cases, elapsed = validate(folder)
    for name in ("test_save.py", "plan.json", "forms.json"):
        assert (first / name).read_bytes() == (folder / name).read_bytes()
    assert cases == reference
    ci = json.loads((folder / "ci.json").read_bytes())
    assert ci["quality"]["mode"] == "assurance" and ci["quality"]["exit_code"] == 0
    assert ci["run_status"] == "passed" and ci["run_id"] == f"fresh-{folder.name}"
    directory = folder / "runs" / ci["run_id"]
    (controller,) = [
        e["duration_ms"]
        for e in map(json.loads, (directory / "run.jsonl").read_bytes().splitlines())
        if e["kind"] == "run.end"
    ]
    starts, clicks, calls = [], [], []
    other = {step: [] for step in ("s1", "s3", "s4")}
    for path in directory.glob("run-gw*.jsonl"):
        for event in map(json.loads, path.read_bytes().splitlines()):
            kind = event["kind"]
            if kind == "note" and event.get("lifecycle_phase") == "browser.worker_start":
                starts.append(event["duration_ms"])
            if kind == "step.end" and event["step"] == "s2":
                assert event["operation"]["method"] == "click"
                clicks.append(event["duration_ms"])
            if kind == "step.end" and event["step"] in other:
                other[event["step"]].append(event["duration_ms"])
            if kind == "test.phase" and event["phase"] == "call":
                calls.append(event["duration_ms"])
    assert (len(starts), len(clicks), len(calls)) == (4, 16, 16)
    assert all(len(times) == 16 for times in other.values())
    return {
        "batch": elapsed,
        "controller": controller,
        "outside_controller": elapsed - controller,
        "median_start": median(starts),
        "median_click": median(clicks),
        "median_call": median(calls),
        "max_click": max(clicks),
        **{step: median(times) for step, times in other.items()},
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    validate = runpy.run_path(sys.argv[1])["validate"]
    root = Path(sys.argv[2])
    first = root / "rc3/versions/release/p0-base"
    reference, _ = validate(first)
    pairs = [
        [measure(root / series / "versions/release" / f"p{i}-{arm}") for arm in ("base", "check")]
        for series in ("rc3", "rc3b")
        for i in range(6)
    ]
    gains = [100 * (1 - b["batch"] / a["batch"]) for a, b in pairs]
    print("batches", len(pairs), "verified per arm", len(reference) * len(pairs))
    print("wins", sum(g > 0 for g in gains), "paired saving %", round(median(gains), 2))
    for key in pairs[0][0]:
        arms = [[row[key] for row in arm] for arm in zip(*pairs, strict=True)]
        print(
            key,
            "medians ms",
            *(round(median(v), 2) for v in arms),
            "max ms",
            *(round(max(v), 2) for v in arms),
        )
