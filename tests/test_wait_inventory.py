"""Portable static audit of candidate waits."""

import json
import runpy
from pathlib import Path

inventory = runpy.run_path(str(Path(__file__).parents[1] / "bench" / "wait_inventory.py"))


def test_wait_sites_preserve_units_without_running_code():
    found = inventory["inspect_source"]("""
import time as t
from asyncio import sleep as pause
raise RuntimeError('must never execute')
t.sleep(0.125)
pause(delay=2)
page.wait_for_timeout(DEBOUNCE)
page.goto("/orders", wait_until="networkidle", timeout=700)
gate.go_online(drain_ms=75)
ex.settle()
t.sleep(0)
ex.wait_for(save, state="enabled")
page.wait_for_load_state("domcontentloaded")
""")
    assert [(r["line"], r["kind"], r["literal_ms"], r["duration"]) for r in found] == [
        (5, "sleep", 125, "fixed"),
        (6, "sleep", 2000, "fixed"),
        (7, "wait_for_timeout", None, "fixed"),
        (8, "networkidle", 700, "budget"),
        (9, "drain_ms", 75, "fixed"),
        (10, "settle", None, "budget"),
    ]


def test_inventory_deduplicates_files_and_reports_incomplete_scans(tmp_path):
    project = tmp_path / "test.py"
    project.write_text('page.wait_for_load_state(state="networkidle")', encoding="utf-8")
    (tmp_path / "broken.py").write_text("password='synthetic-private", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "vendor.py").write_text("time.sleep(5)", encoding="utf-8")
    report = inventory["scan"]([project, tmp_path])
    assert report["files"] == 2
    assert report["counts"] == {"networkidle": 1}
    assert report["errors"][0]["error"] == "SyntaxError"
    assert "synthetic-private" not in json.dumps(report)
