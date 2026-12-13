import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

root = Path(sys.argv[1])


def requests(run):
    ev = [json.loads(line) for line in (run / "run.jsonl").read_text(encoding="utf-8").splitlines()]
    steps = Counter(e["intent"] for e in ev if e["kind"] == "step.start")
    count = Counter(
        e["test"]
        for e in ev
        if e["kind"] == "step.start"
        and e["intent"] in {"commit the search", "go to the second page"}
    )
    get = Counter(
        sum(r["n"] for r in e["reads"] if r["path"] == "/api/rows" and r["method"] == "GET")
        for e in ev
        if e["kind"] == "net"
    )
    return dict(
        rows_get_histogram=dict(get),
        one_commit_or_page=sum(v == 1 for v in count.values()),
        actions=dict(steps),
    )


def stress():
    results = []
    for path in sorted([*root.glob("final/*/result.json"), *root.glob("D-*/result.json")]):
        r = json.loads(path.read_text())
        results.append(dict(**r, **requests(path.parent / r["run_id"])))
    return results


def read(name):
    return json.loads((root / name).read_text(encoding="utf-8-sig"))


def metric(name):
    r = read(name + ".json")
    r.pop("samples")
    return r


def lifecycle(i):
    return {
        k: {key: val for key, val in arm.items() if key != "phases"}
        for k, arm in read(f"iso-{i}.json")["arms"].items()
    }


def summary(r):
    return dict(
        launches=r["launches"],
        digests=r["digests"],
        summary=r["summary"],
        inferred_exit_codes=r["inferred_exit_codes"],
        last=r["records"][-1]["run"],
        additional_failed=sum(len(t.get("collateral_claims", [])) for t in r["records"]),
    )


def main():
    graded = read("regraded.json")
    pair = read("pairs2/result.json")
    pair["pairs"] = [{k: p[k]["ms"] for k in p} for p in pair["pairs"]]
    report = dict(
        base="0dee9532f153dbbd8a7eb211596d903f8a895c5c",
        root=root.as_posix(),
        sha256={
            k: hashlib.sha256(Path(k).read_bytes()).hexdigest()
            for k in (
                "src/testence/discovery.py",
                "src/testence/cli.py",
                "src/testence/mcp.py",
                "src/testence/skeleton.py",
                "bench/corpus/items.py",
                "bench/corpus/run.py",
                "bench/corpus/spec_collection.py",
            )
        },
        score_probe={key: v["right_reason"] for key, v in read("after.json").items()},
        corpus={k: summary(v) for k, v in graded["results"].items()},
        same_signatures=graded["equal"],
        accepted=graded["ok"],
        stress=stress(),
        isolation=[lifecycle(i) for i in (1, 2)],
        pairs=pair,
        forms=read("forms2/result.json"),
        matrix=read("matrix/result.json"),
        snapshot=dict(loaded=metric("loaded"), idle=metric("idle"), extended=metric("extended")),
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
