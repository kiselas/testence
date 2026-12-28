"""Cross-check a private click observer against the original step and its assertions."""

import json
import sys
from pathlib import Path

from click_boundary import TARGETS, valid
from post_check import audit
from post_disappearance import RESET, SAVE

from testence.engine import Target
from testence.evidence import read_serial_ledger

EXPECTED = {
    1: {("s67", "drink"), (None, "distributed")},
    2: {("s80", "w390.reset"), ("s81", "w390.original"), (None, "w390.auto")},
}


def correlate(row, event, kind):
    valid(row)
    assert event["kind"] == "step.end" and event["status"] == "ok"
    op = event["operation"]
    assert op["method"] == "click" and op["dispatch"] == "returned"
    assert row["kind"] == kind
    if row["same"] is None:
        assert row["state"] in (1, 2, 3), "button still available when diagnostic was empty"
        assert event["fingerprint_status"] == "empty" and not event.get("fingerprint")
    else:
        assert row["same"] is True, "different node resolved"
        assert row["state"] == 0 and row["change"] is None
        assert "fingerprint_status" not in event and event["fingerprint"]


def check(suite, z, tag):
    name = f"s8295-ch{tag}-pairedcss"
    folder = z / f"s8295-ch{tag}" / name
    events = list(read_serial_ledger(suite / "runs" / name))
    rows = json.loads((folder / "click-boundary.json").read_bytes())
    indexed = dict(rows)
    assert len(rows) == len(indexed) == 70
    print(tag, "observed", len(rows))
    labels = {
        SAVE.describe(): 1,
        RESET.describe(): 2,
        Target("role", "button", name="Вернуть правило").describe(): 2,
    }
    by_seq = {e["seq"]: e for e in events}
    enter = set()
    for seq, row in rows:
        assert type(seq) is int
        valid(row)
        start, end = by_seq[seq - 1], by_seq[seq]
        assert start["kind"] == "step.start" and end["kind"] == "step.end"
        assert all(start[k] == end[k] for k in ("step", "proof_id", "case_id"))
        if start["target"] in labels:
            correlate(row, end, labels[start["target"]])
        else:
            # Enter on a quantity field also fires a trusted submit-button click.
            # Its post-step diagnostic intentionally resolves the *input*.
            assert start["case_id"] == "banquets.ru.core-464" and "Enter" in start["intent"]
            assert start["target"].endswith(" .banquet-quantity'")
            assert row["kind"] == 1 and row["same"] is False
            assert end["status"] == "ok" and end["fingerprint"]["tag"] == "input"
            enter.add(start["step"])
    assert enter == {"s47", "s70", "s93"}
    for key in TARGETS:
        case, step = key
        (event,) = [
            e
            for e in events
            if e["kind"] == "step.end" and e.get("case_id") == case and e.get("step") == step
        ]
        row = indexed[event["seq"]]
        print(case, step, event["seq"], row)
        correlate(row, event, TARGETS[key])
        for expected_step, suffix in EXPECTED[row["kind"]]:
            (proof,) = [
                e
                for e in events
                if e["kind"] == "assertion" and e.get("assertion_id") == case + "." + suffix
            ]
            assert proof["seq"] > event["seq"] and proof["proof_id"] == event["proof_id"]
            assert proof.get("step") == expected_step and proof["outcome"] == "passed"
        for wrong in (
            dict(row, state=0, reason=0, change=None, same=None),
            dict(row, same=False),
            dict(row, change=row["read"] + 1),
            dict(row, kind=3 - row["kind"]),
        ):
            try:
                correlate(wrong, event, TARGETS[key])
            except AssertionError:
                continue
            raise AssertionError("invalid observer accepted")
    audit(suite, z, tag, True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for tag in sys.argv[3:]:
        assert len(tag) == 1 and tag.isalpha()
        check(Path(sys.argv[1]), Path(sys.argv[2]), tag)
