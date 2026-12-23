"""Reproduce the two unsafe shortcuts on synthetic paths only."""

import sys
from pathlib import Path
from unittest.mock import patch

from testence.oracle import _source_path


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source-cost"))
    from measure import measure, normalized

    cwd = Path.cwd()
    source = cwd / "nested" / "review.py"

    def denied(item):
        if item == cwd:
            raise PermissionError
        return item

    with patch.object(Path, "resolve", denied):
        assert normalized(source, "current") == _source_path(str(source)) == "review.py"
        assert normalized(source, "relative") == "nested/review.py"

    def retarget():
        for target in ("one", "two"):

            def resolve(item, destination=target):
                return cwd / destination / "review.py" if item == source else item

            with patch.object(Path, "resolve", resolve):
                yield "same-attempt", str(source), "21"

    expected = ["one/review.py:21", "two/review.py:21"]
    assert measure(retarget(), "current")[1] == expected
    assert measure(retarget(), "reuse")[1] == [expected[0]] * 2
    assert [f"{_source_path(path)}:{line}" for _, path, line in retarget()] == expected
    print("Both rejected variants diverged. The selected path matched both controls.")


if __name__ == "__main__":
    main()
