"""Measure the two specific five-check waits on the original synthetic CORE-463 failures."""

import json
import sys
from pathlib import Path

from stand.review_cycle import load
from stand.review_ui import review

from testence.contracts import load_plan


def waits(events, prefix):
    ids = [
        f"banquets.ru.core-463.{prefix}.{suffix}" for suffix in ("heading", "doc", "state", "sum")
    ]
    anchors = [
        i
        for i, e in enumerate(events)
        if e["kind"] == "assertion" and e.get("assertion_id") == ids[0]
    ]
    (index,) = anchors
    pos = index - 1
    elapsed = []
    for key in (ids[0], None, *ids[1:]):
        start = events[pos]
        pos += 1
        if start["kind"] != "step.start":
            raise ValueError("unexpected transition")
        if key is not None:
            event = events[pos]
            if (
                event["kind"],
                event.get("assertion_id"),
                event.get("step"),
                event.get("outcome"),
            ) != ("assertion", key, start["step"], "failed"):
                raise ValueError("expected failed text receipt")
            pos += 1
        elif start["intent"] != "expect 1 of css='section.banquet-panel article.banquet-row'":
            raise ValueError("different count check")
        end = events[pos]
        if (end["kind"], end["step"], end["status"], end["soft"]) != (
            "step.end",
            start["step"],
            "fail",
            True,
        ) or end.get("children"):
            raise ValueError("missing leaf wait")
        elapsed.append(end["duration_ms"])
        pos += 1
    return elapsed


def main():
    plan = load_plan(Path("specs/banquet-back.md"))
    for number in sys.argv[1:]:
        _, run = load(Path(f"runs/nd058-{int(number)}"))
        summary = review(run, [plan])
        if summary["ui"] != {"required": 31, "reached": 31, "bound": 31, "bound_passed": 23}:
            raise ValueError("unexpected coverage")
        runs = [waits(run.events, p) for p in ("work", "paper")]
        print(
            json.dumps({"id": number, "ms": runs, "total_s": round(sum(map(sum, runs)) / 1000, 3)})
        )  # noqa: T201


if __name__ == "__main__":
    main()
