"""Cross-check proof identity, targets and operation history against the reverse run."""

import sys
from pathlib import Path
from statistics import median, quantiles

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-30"))
import report_times as times  # noqa: E402

KEYS = """
kind seq test event_id case_id variant_id attempt_id proof_id claim_id assertion_id
step source operation weakenings oracle_kind outcome status expected fingerprint
""".split()


def read(path, size, reverse):
    cases = times.phases.lines(path / "cycles.jsonl")
    log = times.phases.lines(path / "source/run.jsonl")
    assert len(cases) == 48 and len(log) == 4988
    sizes = size if isinstance(size, tuple) else (size,) * len(cases)
    for c, expected in zip(cases, sizes, strict=True):
        assert type(expected) is int and expected in (2, 100)
        assert c["variant"] == c["arm"] ^ reverse and c["n"] == expected
    times.cycle.verify(path, cases)
    times.browser.review.check_content(cases, log)
    times.receipts.inspect_receipts(cases, log)
    times.challenge_last(path, cases, log, 30)
    proof = []
    for event in log:
        entry = {k: event[k] for k in KEYS if k in event}
        if event.get("outcome") == "passed":
            entry["actual"] = event["actual"]
        if event["kind"] == "step.start" and event["step"] != "s1":
            entry["target"] = event.get("target")
        proof.append(entry)
    return proof, [r for r in cases if r["i"] >= 0 and r["fault"] == "ok"]


def stats(values):
    return [
        round(x, 2)
        for x in (median(values), quantiles(values, n=20, method="inclusive")[-1], sum(values))
    ]


def compare(root, size, nested):
    old, a = read(root / f"save-{size}-{nested}-0", size, 0)
    new, b = read(root / f"save-{size}-{nested}-1", size, 1)
    for x, y in zip(old, new, strict=True):
        assert x == y, (
            x["seq"],
            x["kind"],
            [k for k in x.keys() | y.keys() if x.get(k) != y.get(k)],
        )
    assert len(a) == len(b) == 40
    for field in ("observed", "checks", "cycle"):
        groups = [[r[field] for r in a + b if r["variant"] == v] for v in (0, 1)]
        x, y = groups
        assert len(x) == len(y) == 40
        diff = [q - p for p, q in zip(x, y, strict=True)]
        print(
            "combined",
            size,
            nested,
            field,
            stats(x),
            stats(y),
            "paired",
            round(median(diff), 2),
            "wins",
            sum(d < 0 for d in diff),
            "total %",
            round(100 * (sum(y) / sum(x) - 1), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for n in (2, 100):
        for fragments in (0, 1):
            compare(Path(sys.argv[1]), n, fragments)
