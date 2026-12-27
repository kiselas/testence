"""Only compare matched runs. Preserve each divergent visual observation."""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-44"))
from analyze import compare, dist, inspect, read, record  # noqa: E402


def measure(root):
    times = read(root / "times.json")
    assert set(times) == {"page", "context"}
    result = {}
    reference = None
    for mode in ("page", "context"):
        assert len(times[mode]) == 6
        series = result[mode] = []
        for i, elapsed in enumerate(times[mode]):
            path = root / f"p{i}-{mode}"
            stats, report, identity = inspect(path, mode, mixed=False)
            if reference is None:
                reference = identity
            assert reference == identity
            clicks = record(path, "plain")
            data = read(path / "result.json")
            assert data["pytest"] == data["ci"] == 0 and data["verified"] == data["variants"] == 12
            for phase in ("context.create", "context.configure", "page.create", "page.emulation"):
                (bucket,) = [row for row in data["timing"]["lifecycle"] if row["name"] == phase]
                assert bucket["n"] == 12
                stats[phase] = [bucket["ms"]]
            series.append(
                dict(
                    elapsed=elapsed,
                    through=data["clock"]["through_ci_ms"],
                    wall=report["wall_ms"],
                    report=report,
                    first=[r["engine"] for r in clicks if r["role"] == "first"],
                    rest=[r["engine"] for r in clicks if r["role"] == "rest"],
                    **{
                        k: sum(stats[k])
                        for k in (
                            "context.create",
                            "context.configure",
                            "page.create",
                            "page.emulation",
                            "attempt.all",
                        )
                    },
                )
            )
    for a, b in zip(result["page"], result["context"], strict=True):
        assert compare(a["report"], b["report"])["workload"]["wall_change_pct"] is not None
    for k in result["page"][0]:
        if k == "report":
            continue
        a, b = ([r[k] for r in series] for series in result.values())
        if k in ("first", "rest"):
            print(k, dist(sum(a, [])), dist(sum(b, [])))
            continue
        changes = [y - x for x, y in zip(a, b, strict=True)]
        print(
            k,
            dist(a),
            dist(b),
            "wins",
            sum(x < 0 for x in changes),
            "paired",
            round(statistics.median(changes), 4),
            "totals",
            round(sum(a), 4),
            round(sum(b), 4),
            "pct",
            round(100 * (sum(b) / sum(a) - 1), 3) if sum(a) else None,
        )
    (root / "summary.json").write_text(json.dumps(result, indent=2))


def profiles(root):
    base, candidate = [read(root / mode / "profile.json") for mode in ("page", "context")]
    assert set(base) == set(candidate) == {"off", "enabled", "device"}
    for mode in base:
        assert (
            set(base[mode]) == set(candidate[mode]) == {"main", "popup", "paper", "reset", "reload"}
        )
        for step, observed in base[mode].items():
            changed = candidate[mode][step]
            assert observed["duration"] == changed["duration"] == ("2s" if mode == "off" else "0s")
            if step != "popup" or mode == "off":
                assert observed == changed
            else:
                assert observed["first"] is observed["profile"]["reducedMotion"] is False
                assert changed["first"] is changed["profile"]["reducedMotion"] is True
                assert observed["visible"] == "Standard" and changed["visible"] == "Reduced"
                assert dict(observed["profile"], reducedMotion=True) == changed["profile"]
                print("regression", mode, step, observed["visible"], changed["visible"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]))
    profiles(Path(sys.argv[1]))
