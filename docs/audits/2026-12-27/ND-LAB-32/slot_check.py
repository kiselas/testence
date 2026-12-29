"""Exercise the slot traversal on a locally exported S8-391 selector without changing either checkout."""

import runpy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from testence.engine import playwright_cdp, rendered_text


def compose(candidate):
    old = """        for (let child = node.firstChild; child; child = child.nextSibling)
            if (collect(child, fragments, needle)) return true;
        return node.shadowRoot && collect(node.shadowRoot, fragments, needle);"""
    current = rendered_text.SELECTOR
    start = current.index("        // Read distributed children")
    end = current.index("    function normalize", start)
    traversal = current[start:end].removesuffix("    }\n").rstrip()
    excluded = "['STYLE','SCRIPT','NOSCRIPT','INPUT']"
    assert candidate.count(old) == candidate.count(excluded) == 1
    return candidate.replace(old, traversal).replace(
        excluded, "['SLOT','STYLE','SCRIPT','NOSCRIPT','INPUT']"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    mode = sys.argv[2]
    assert mode in ("original", "composed")
    selector = runpy.run_path(str(root / "neighbor.py"))["SELECTOR"]
    tests = ["tests/test_rendered_slots.py"]
    if mode == "composed":
        selector = compose(selector)
        tests.append(str(root / "test_neighbor.py"))
    with (
        patch.object(playwright_cdp, "SELECTOR", selector),
        patch.object(rendered_text, "SELECTOR", selector),
    ):
        raise SystemExit(
            pytest.main(
                ["-q", "--tb=short", "-p", "no:cacheprovider", f"--basetemp={root / mode}", *tests]
            )
        )
