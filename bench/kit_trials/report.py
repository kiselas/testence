"""Join the immutable author records with per-case JUnit durations and graded ledgers."""

import hashlib
import json
import math
import random
import statistics
import sys
from pathlib import Path
from xml.etree import ElementTree

from author import MODEL, SEED, page_schedule, schedule
from cases import CASES


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    if not values:
        return None
    return dict(
        n=len(values),
        p50=round(statistics.median(values), 4),
        p90=sorted(values)[math.ceil(len(values) * 0.9) - 1],
        total=round(sum(values), 4),
    )


def paired(rows, metric):
    diffs = []
    for case in CASES:
        by_arm = {r["arm"]: r[metric] for r in rows if r["id"] == case["id"]}
        if all(by_arm.get(k) is not None for k in ("kits", "full")):
            diffs.append(round(by_arm["full"] - by_arm["kits"], 4))
    if not diffs:
        return None
    rng = random.Random(SEED)
    samples = sorted(statistics.median(rng.choices(diffs, k=len(diffs))) for _ in range(10000))
    return dict(
        n=len(diffs),
        kits_lower=sum(x > 0 for x in diffs),
        ties=diffs.count(0),
        median_full_minus_kits=round(statistics.median(diffs), 4),
        bootstrap_95=[round(samples[i], 4) for i in (249, 9749)],
    )


def summarize(rows):
    return {
        arm: dict(
            completed=sum(r["ok"] for r in rows if r["arm"] == arm),
            **{
                metric: stats(
                    [r[metric] for r in rows if r["arm"] == arm and r[metric] is not None]
                )
                for metric in (
                    "seconds",
                    "active_s",
                    "input_tokens",
                    "cached_input_tokens",
                    "output_tokens",
                    "prompt_bytes",
                    "targets",
                    "statements",
                    "tools",
                )
            },
        )
        for arm in ("full", "kits")
    }


def check_inventory(out, proof, authored, manifest):
    if authored != read(manifest) or set(proof["cases"]) != set(authored):
        raise ValueError(f"{out}: the submitted action inventory changed")
    for key, actions in authored.items():
        source = (out / "project" / "tests" / f"test_{key}.py").read_text(encoding="utf-8")
        if "".join("    " + s + "\n" for s in actions) not in source:
            raise ValueError(f"{out}: actions changed for {key}")


def page_results(root):
    directory = root / "batch"
    records = read(directory / "rows.json")
    if [(r["id"], r["arm"]) for r in records] != [(c["id"], a) for c, a in page_schedule()]:
        raise ValueError("incomplete page trial")
    result = {}
    for arm in ("full", "kits"):
        attempts = [r for r in records if r["arm"] == arm]
        authored = {k: v for r in attempts for k, v in r.get("actions", {}).items()}
        out = root / f"batch-{arm}-proof"
        proof = read(out / "result.json")
        check_inventory(out, proof, authored, directory / f"{arm}.json")
        runs = proof["runs"]
        if [r["phase"] for r in runs] != ["healthy", "defect", "restored"]:
            raise ValueError(f"{arm}: missing batch phase")
        failed = [c["id"] for c in CASES if not proof["cases"].get(c["id"], {}).get("ok")]
        individual = read(root / "trials" / f"{arm}.json")
        result[arm] = dict(
            same_as_individual=sum(individual.get(k) == v for k, v in authored.items()),
            passed=len(CASES) - len(failed),
            failed=failed,
            all_checks=proof["ok"],
            seconds=stats([r["seconds"] for r in attempts]),
            calls=[{k: v for k, v in r.items() if k != "actions"} for r in attempts],
            runs=[
                dict(
                    run_id=r["run_id"],
                    ok=r["ok"],
                    seconds=r["seconds"],
                    assurance=r["inspection"]["assurance"],
                    integrity_errors=r["inspection"]["integrity_errors"],
                )
                for r in runs
            ],
            statements=sum(map(len, authored.values())),
            targets=sum(s.count("Target(") for lines in authored.values() for s in lines),
            **{
                metric: sum((r.get("usage") or {}).get(metric, 0) for r in attempts)
                for metric in ("input_tokens", "cached_input_tokens", "output_tokens")
            },
        )
    return result


def collect(root):
    attempts = read(root / "trials/rows.json")
    if [(r["id"], r["arm"]) for r in attempts] != [(c["id"], a) for c, a in schedule()]:
        raise ValueError("missing, reordered or duplicate attempts")
    receipts = {}
    rows = []
    arms = ["reference", "full", "kits"]
    if (root / "loopback-proof").is_dir():
        arms.append("loopback")
    for arm in arms:
        out = root / f"{arm}-proof"
        proof = read(out / "result.json")
        runs = proof["runs"]
        if [r["phase"] for r in runs] != ["healthy", "defect", "restored"]:
            raise ValueError(f"{arm}: missing phase")
        receipts[arm] = [
            dict(
                run_id=r["run_id"],
                phase=r["phase"],
                seconds=r["seconds"],
                errors=r["errors"],
                ok=r["ok"],
                assurance=r["inspection"]["assurance"],
                integrity_errors=r["inspection"]["integrity_errors"],
            )
            for r in runs
        ]
        if arm in {"reference", "loopback"}:
            if not proof["ok"] or len(proof["cases"]) != 24:
                raise ValueError(f"invalid {arm} proof")
            if arm == "loopback":
                manifest = root / "batch" / "kits.json"
                check_inventory(out, proof, read(manifest), manifest)
            continue
        authored = {r["id"]: r["actions"] for r in attempts if r["arm"] == arm and r["valid"]}
        check_inventory(out, proof, authored, root / "trials" / f"{arm}.json")
        times = {}
        for run in runs:
            for t in ElementTree.parse(out / (run["run_id"] + ".xml")).iter("testcase"):
                times.setdefault(t.get("name").removeprefix("test_"), []).append(
                    float(t.get("time"))
                )
        for row in attempts:
            if row["arm"] != arm:
                continue
            key = row["id"]
            usage = row.get("usage") or {}
            case = proof["cases"].get(key)
            seconds = times.get(key, [])
            ok = bool(
                row["valid"]
                and case
                and case["ok"]
                and len(seconds) == 3
                and not any(r["inspection"]["integrity_errors"] for r in runs)
            )
            actions = row.get("actions")
            rows.append(
                dict(
                    id=key,
                    arm=arm,
                    seconds=row["seconds"],
                    valid=row["valid"],
                    ok=ok,
                    active_s=round(row["seconds"] + sum(seconds), 3)
                    if ok and len(seconds) == 3
                    else None,
                    junit_s=seconds,
                    tools=row.get("tools"),
                    prompt_bytes=row["prompt_bytes"],
                    input_tokens=usage.get("input_tokens"),
                    cached_input_tokens=usage.get("cached_input_tokens"),
                    output_tokens=usage.get("output_tokens"),
                    statements=len(actions) if actions else None,
                    targets=sum(line.count("Target(") for line in actions) if actions else None,
                    error=row.get("error"),
                    bad_phases=[phase for phase, p in case["phases"].items() if not p["ok"]]
                    if case
                    else ["not generated"],
                )
            )
    return dict(
        model=MODEL,
        seed=SEED,
        build={
            p.relative_to(root / "ui" / "dist").as_posix(): sha(p)
            for p in sorted((root / "ui" / "dist").rglob("*"))
            if p.is_file()
        },
        source_base="0dee9532f153dbbd8a7eb211596d903f8a895c5c",
        sha256={
            path.as_posix(): sha(path)
            for path in [
                *sorted(Path("bench/kit_trials").glob("*.py")),
                *sorted(Path("bench/kit_trials/ui").glob("*.*")),
                *[
                    Path("src/testence/kits") / f"{name}.py"
                    for name in ("recognize", "_support", "mui", "antd", "vue", "angular_material")
                ],
                Path("bench/sut/koobiq/dist/stand.json"),
            ]
        },
        schedule=read(root / "trials/schedule.json"),
        summary=summarize(rows),
        batch=page_results(root) if (root / "batch").is_dir() else None,
        paired={k: paired(rows, k) for k in ("seconds", "active_s", "output_tokens", "targets")},
        runs=receipts,
        attempts=rows,
    )


if __name__ == "__main__":
    report = collect(Path(sys.argv[1]))
    print(json.dumps(report, indent=2))
