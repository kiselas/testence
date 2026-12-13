"""Apply the final grader to saved ledgers without rerunning actions."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path("bench/corpus").resolve()))
import run  # noqa: E402


def regrade(root):
    records = []
    digests = set()
    launches = 0
    inferred = 0
    original = json.loads((root / "result.json").read_text(encoding="utf-8"))
    for entry in original["records"]:
        key = entry["item"]
        item = next(i for i in run.ITEMS if i.id == key)
        path = root / "runs" / entry["run_dir"]
        events = list(run.load_run(path))
        rc = entry.get("exit_code")
        if rc is None:
            # Early format persisted only the result of the strict exit consistency check.
            # Never infer a successful exit for an incomplete run.
            if not entry["complete"]:
                raise ValueError(f"{path}: incomplete run without exit code")
            inferred += 1
            rc = int(bool(entry["failed_claims"]))
        result = run.grade_events(item, events, rc)
        result["heal_proposals"] = [
            c
            for c in item.expect_claims
            if (path / f"spec_collection.py__{run.CLAIMS[c]}" / "pack" / "heal.json").is_file()
        ]
        checks = run.evaluate(item, result)
        records.append(dict(item=key, stratum=item.stratum, run=entry["run_dir"], **checks))
        launches += sum(e.get("lifecycle_phase") == "browser.launch" for e in events)
        digests.update(e.get("test_digest") for e in events if e["kind"] == "test.end")
    summary = run.summarize(records)
    return dict(
        summary=summary,
        records=records,
        launches=launches,
        inferred_exit_codes=inferred,
        digests=sorted(digests),
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    results = {name: regrade(root / name) for name in (".", "reuse", "confirm")}
    for name, r in results.items():
        print(name, r["summary"], r["launches"], r["digests"])

    def signature(r):
        return (
            r["item"],
            r["observed"],
            r["failed_claims"],
            r.get("matched_claims"),
            r.get("heal_proposed"),
        )

    signatures = {k: [signature(r) for r in results[k]["records"]] for k in results}
    equal = signatures["."] == signatures["reuse"] and signatures["."][:9] == signatures["confirm"]
    ok = (
        equal
        and [len(s) for s in signatures.values()] == [51, 51, 9]
        and all(
            not r["summary"]["unstable"] and all(run._accepted(rec) for rec in r["records"])
            for r in results.values()
        )
    )
    with (root / "regraded.json").open("x", encoding="utf-8") as f:
        json.dump(dict(results=results, equal=equal, ok=ok), f, indent=2)
    sys.exit(int(not ok))
