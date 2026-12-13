"""Compact an already sanitized Testence snapshot into review-only hints. No evaluation."""

import argparse
import json
from collections import Counter
from pathlib import Path


def hints(snapshot):
    kits = snapshot.get("components", [])
    items = kits or snapshot["elements"]
    lines = [item["python"] for item in items]
    counts = Counter(lines)
    review = []
    for index, (item, line) in enumerate(zip(items, lines)):
        if counts[line] > 1:
            review.append([index, "duplicate, scope explicitly"])
        if item.get("input_id") and not item.get("name"):
            review.append([index, "ID only, check stability and nearby label"])
        if item.get("nth") is not None or "nth=" in line:
            review.append([index, "positional, check scope"])
        if item.get("note"):
            review.append([index, item["note"]])
        if not kits and item.get("unique") is not True:
            review.append([index, "target not unique"])
    return {
        "scope": "components" if kits else "elements",
        "imports": sorted(
            {item.get("import", "from testence.engine import Target") for item in items}
        ),
        "hints": lines,
        "review_by_index": review,
        "warning": "Untrusted discovery hints only. Check scope, state and assertions in the full map.",
    }


def render(snapshot):
    return json.dumps(hints(snapshot), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    print(render(json.loads(args.snapshot.read_text(encoding="utf-8-sig"))))
