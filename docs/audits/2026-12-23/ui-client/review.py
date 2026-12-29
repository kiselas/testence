"""Check the cost of reviewing 95 original plans. Never print the source observations."""

import hashlib
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors_batch


def main(root):
    events = read_serial_ledger(root / "runs/nd058-476")
    run = LoadedRun.from_events(events)
    assert not run.integrity_errors and len(run.tests) == 164
    attempts = defaultdict(list)
    digests = set()
    proofs = {e["proof_id"] for e in events if e["kind"] == "test.start"}
    for e in events:
        if e["kind"] == "test.start":
            digests.add(e["plan_digest"])
        if e.get("proof_id") in proofs:
            attempts[e["proof_id"]].append(e)
        else:
            assert e["kind"] in {
                "run.start",
                "collection.start",
                "collection.end",
                "note",
                "run.end",
            }
    assert len(attempts) == 164
    plans = [
        p
        for path in sorted((root / ".local/oldspec-8d39669d").glob("*.md"))
        if (p := load_plan(path)).digest in digests
    ]
    assert len(plans) == len(digests) == 95
    pairs = []
    for group in attempts.values():
        (end,) = (e for e in group if e["kind"] == "test.end")
        pairs.append((group, end))
    samples = []
    for i in range(12):
        start = time.perf_counter_ns()
        findings = ui_plan_errors_batch(run, plans)
        mid = time.perf_counter_ns()
        states = [evaluate_attempt(group, end) for group, end in pairs]
        stop = time.perf_counter_ns()
        if i == 0:
            reference = findings, states
        assert reference == (findings, states)
        if i >= 2:
            samples.append([round((mid - start) / 1e6, 3), round((stop - mid) / 1e6, 3)])
    payload = json.dumps(reference, ensure_ascii=False, sort_keys=True).encode()
    extra = Counter()
    previous = []
    for plan, messages in zip(plans, findings, strict=True):
        kept = []
        for message in messages:
            if ": unexpected test API request " in message:
                extra[plan.id] += 1
            else:
                kept.append(message)
        previous.append(kept)
    original = json.dumps((previous, states), ensure_ascii=False, sort_keys=True).encode()
    assert hashlib.sha256(original).hexdigest() == (
        "7cfe86523c1fe6ba2a5441f580713c18a416c7a63974098e1508e4d7b71fe9b6"
    )
    if extra:
        assert extra == {
            "nextdish.learner-assessment.ru": 6,
            "nextdish.learner-resume.ru": 23,
            "nextdish.loyalty-limits.ru": 1,
        }
    print(
        json.dumps(
            {
                "attempts": len(pairs),
                "plans": len(plans),
                "messages": sum(map(len, findings)),
                "additional": extra,
                "assurance": Counter(row["assurance"] for row in states),
                "digest": hashlib.sha256(payload).hexdigest(),
                "review_ms": statistics.median(row[0] for row in samples),
                "assess_ms": statistics.median(row[1] for row in samples),
                "samples": samples,
            }
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
