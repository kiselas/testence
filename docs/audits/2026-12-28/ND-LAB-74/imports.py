"""Time the pytest plugin after pytest is available in separate processes."""

import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median

CODE = """import pytest,time,sys,json,os
from pathlib import Path
start=time.perf_counter_ns()
import testence.pytest_plugin as plugin
elapsed=time.perf_counter_ns()-start
assert Path(plugin.__file__).resolve().parents[1]==Path(os.environ["PYTHONPATH"])
print(json.dumps([elapsed / 1e6,"testence.testplan" in sys.modules]))
"""


def main(root):
    paths = {"old": root / "1317dbc/src", "new": Path.cwd() / "src"}
    data = {name: [] for name in paths}
    for i in range(-2, 20):
        for rev in list(paths)[:: (-1 if i % 2 else 1)]:
            env = dict(os.environ, PYTHONPATH=str(paths[rev]))
            env.pop("ALLURE_TESTPLAN_PATH", None)
            result = subprocess.check_output([sys.executable, "-c", CODE], env=env, timeout=30)
            ms, loaded = json.loads(result)
            assert loaded == (rev == "old")
            if i >= 0:
                data[rev].append(ms)
    delta = [b - a for a, b in zip(data["old"], data["new"], strict=True)]
    print(
        "median",
        *[round(median(v), 3) for v in [data["old"], data["new"], delta]],
        "faster",
        sum(d < 0 for d in delta),
    )
    (root / "imports.json").write_text(json.dumps(data))


if __name__ == "__main__":
    assert __debug__
    main(Path(sys.argv[1]).resolve())
