"""Verify the compact projection against the local sanitized discovery records."""

import json
import statistics
import sys
from pathlib import Path

from agent_map import hints, render


def main():
    directory = Path(sys.argv[1])
    summary = {}
    for family, pages in (("stand", ["en-US", "ru-RU"]), ("form", ["vue", "angular"])):
        sizes, compact = [], []
        for page in pages:
            for index in range(3):
                raw = (directory / f"{page}-{index}.json").read_bytes()
                snapshot = json.loads(raw)
                result = hints(snapshot)
                source = snapshot["components"] if family == "stand" else snapshot["elements"]
                assert result["hints"] == [item["python"] for item in source]
                if family == "stand":
                    assert len(source) == 14
                    assert len(result["review_by_index"]) == 1
                    assert source[result["review_by_index"][0][0]]["input_id"]
                    assert set(result["imports"]) == {item["import"] for item in source}
                else:
                    assert [item["target"]["name"] for item in source] == ["Name", "Save"]
                    assert not result["review_by_index"]
                sizes.append(len(raw))
                compact.append(len(render(snapshot).encode()))
        summary[family] = dict(
            n=len(sizes),
            bytes_p50=statistics.median(sizes),
            projected_p50=statistics.median(compact),
        )
    duplicate = {"python": "repeated", "unique": False}
    output = hints({"elements": [duplicate, duplicate]})
    assert output["hints"] == ["repeated", "repeated"]
    assert {i for i, _ in output["review_by_index"]} == {0, 1}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
