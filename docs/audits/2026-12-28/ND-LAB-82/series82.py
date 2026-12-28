"""An isolated prototype and unmodified tree. Alternate full processes on the same host."""

import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REV = "a66269f"
DIRECT = """        if (token.startsWith('tid-')) {
            const id = token.slice(4);
            if (!/^[A-Za-z0-9_-]+$/.test(id)) throw new Error("invalid id");
            const result = root.createElement("span");
            const find = (scope) => {
                const node = scope.querySelector('[data-testid="' + id + '"]');
                if (node) return node;
                for (const host of scope.querySelectorAll("*")) {
                    if (!host.shadowRoot) continue;
                    const child = find(host.shadowRoot);
                    if (child) return child;
                }
                return null;
            };
            const node = find(root);
            if (node) result.setAttribute("data-scan", JSON.stringify(fingerprint(node)));
            return [result];
        }
"""
BEFORE = """                fingerprint = self._require_page().evaluate(
                    self._DIRECT_FINGERPRINT, [target.value, None]
                )"""
AFTER = """                if re.fullmatch(r"[A-Za-z0-9_-]+", target.value):
                    raw = self._require_page().locator(
                        "testence_scan=tid-" + target.value
                    ).get_attribute("data-scan", timeout=500)
                    fingerprint = json.loads(raw) if raw else None
                else:
    """ + BEFORE.replace("\n", "\n    ")


def replace(path, needle, replacement):
    text = path.read_text(encoding="utf-8")
    assert text.count(needle) == 1
    path.write_bytes(text.replace(needle, replacement).encode())


def create(root):
    data = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=zip",
            REV,
            "src",
            "bench/session_scale.py",
            "bench/session_form.py",
        ]
    )
    for arm in ("base", "scan"):
        folder = root / arm
        folder.mkdir()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(folder)
    engine = root / "scan/src/testence/engine"
    marker = "        if (token === 'ancestors')"
    replace(engine / "outcome_snapshot.py", marker, DIRECT + marker)
    replace(engine / "playwright_cdp.py", BEFORE, AFTER)
    replace(engine / "playwright_cdp.py", "import re\n", "import json\nimport re\n")


def cycle(root, mode, size, count):
    parent = root / f"{mode}-{size}"
    parent.mkdir()
    times = {}
    for i in range(count):
        for arm in ("base", "scan")[:: 1 if i % 2 == 0 else -1]:
            path = parent / f"p{i}-{arm}"
            with path.with_suffix(".log").open("x") as log:
                begin = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", str(HERE / "orders82.py"), str(path), size, mode],
                    env=dict(os.environ, ND82_TREE=str(root / arm)),
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                times[path.name] = time.perf_counter() - begin
            print(path.name, round(times[path.name], 3), flush=True)
            (parent / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    root = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "prepare":
        create(root)
    else:
        mode, size = sys.argv[2:]
        assert mode in ("stock", "probe") and size in ("small", "large")
        cycle(root, mode, size, 2 if mode == "probe" else 4)
