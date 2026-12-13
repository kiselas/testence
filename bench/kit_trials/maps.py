"""Capture the same five healthy routes with the chosen Testence installation."""

import json
import sys
import time
from pathlib import Path

from cases import CASES

from testence.config import Settings
from testence.discovery import snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.kits import recognize

KINDS = {
    "kbq": "koobiq.select",
    "mui": "mui.autocomplete",
    "antd": "antd.table",
    "angular": "angular_material.select",
    "vue": "vue.teleport",
}


def main(root, url, arm):
    if arm not in {"full", "kits"}:
        raise ValueError(arm)
    folder = root / arm
    folder.mkdir(parents=True)
    print(recognize.__file__)
    engine = PlaywrightCdpEngine(url, headed=False, viewport={"width": 1280, "height": 900})
    engine.start()
    try:
        for kit, route in {c["kit"]: c["path"] for c in CASES}.items():
            engine.goto(route)
            started = time.perf_counter()
            options = {"components_only": True} if arm == "kits" else {}
            data = snapshot(engine, Settings(), rows=True, **options)
            elapsed = round(time.perf_counter() - started, 3)
            (folder / f"{kit}.json").write_text(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
            )
            hints = [item["python"] for item in data["components"] if item["kind"] == KINDS[kit]]
            print(kit, elapsed, len(data["elements"]), hints, flush=True)
            if not data["aria"] or (arm == "kits" and not hints):
                raise ValueError(f"missing map for {kit}")
            if arm == "kits":
                baseline = json.loads((root / "full" / f"{kit}.json").read_text(encoding="utf-8"))
                if data["aria"] != baseline["aria"]:
                    raise ValueError(f"different ARIA for {kit}")
    finally:
        engine.stop()


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
