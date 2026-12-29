"""One serial AB/BA matrix with both variants using linked poll receipts."""

import os
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-27/ND-LAB-53"))
import contract  # noqa: E402
import run  # noqa: E402


def review(root):
    contract.verify([root])
    times = run.read(root / "times.json")
    assert set(times) == {"base", "new"} and all(len(v) == 6 for v in times.values())
    ref = None
    for i in range(6):
        pair = []
        for side in ("base", "new"):
            path = root / f"p{i}-{side}"
            data = run.check(path, "full")
            stats, timing, work = run.inspect(path, run.NEW, mixed=True)
            pair.append(timing)
            details, clicks = run.review(path, data)
            signature = (
                work,
                details,
                (path / "plan.json").read_bytes(),
                (path / "test_save.py").read_bytes(),
            )
            if ref is None:
                ref = signature
            assert signature == ref
            events = run.read_raw_run(path / "runs" / data["id"])
            linked = set()
            for e in events:
                if e["kind"] not in ("oracle", "assertion"):
                    continue
                link = e.get("persistence") or {}
                if link.get("calls", 0) > 1:
                    assert "first_read_id" in link and "first_read_digest" in link
                    linked.add(e["test"].split("[")[-1][:-1])
            assert {"delayed", "stable"} <= linked
            print(
                path.name,
                sum(data["reads"].values()),
                round(stats["controller"][0], 2),
                median(clicks["first"]),
                median(clicks["later"]),
            )
        result = run.compare(*pair)["workload"]
        assert result["wall_change_pct"] is None
        assert set(result["differences"]) <= {"polling"}
        for label in ("before", "after"):
            assert set(result[label]["issues"]) == {
                "assurance_gap",
                "nonpassing_test",
                "unsuccessful_run",
            }
    delta = [b - a for a, b in zip(times["base"], times["new"], strict=True)]
    print(
        "seconds",
        [round(v, 3) for v in delta],
        "median",
        round(median(delta), 3),
        "wins",
        sum(x < 0 for x in delta),
    )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "capture":
        run.REVISIONS = {"base": "7fc2adb", "new": sys.argv[3]}
        run.capture(root)
    else:
        assert sys.argv[2] == "review"
        review(root)
