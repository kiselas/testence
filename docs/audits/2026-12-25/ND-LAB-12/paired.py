"""Reuse ND-LAB-10 with both arms going through the engine and evidence writer."""

import argparse
import json
import runpy
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from testence.engine import outcome_snapshot as scan

prior = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "2026-12-23/ND-LAB-10/repeated.py")
)
original = prior["prior"]["trial"]


def previous(page, locator, css=None):
    """4043416 scan, including the native row order correction."""
    parts = scan._LIST.fullmatch(css) if css and ":has(" in css else None
    if parts:
        row, marker, field = parts.groups()
        parents = page.locator(marker).locator("testence_scan=ancestors")
        rows = parents.and_(page.locator(row))
        locator = rows.locator(field).and_(page.locator(field)) if field else rows
    query = (
        page.locator("testence_scan=start")
        .or_(locator.first.locator("testence_scan=fingerprint"))
        .or_(page.locator("testence_scan=end"))
    )
    raw = query.get_attribute("data-scan", timeout=500)
    return json.loads(raw) if raw else None


def trial(engine, writer, page, url, target, case, variant, arm):
    with patch.object(scan, "fingerprint", previous) if arm == 0 else nullcontext():
        return original(engine, writer, page, url, target, case, variant, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    prior["prior"]["trial"] = trial
    prior["main"](args.out.resolve(), args.pairs, args.reverse)
