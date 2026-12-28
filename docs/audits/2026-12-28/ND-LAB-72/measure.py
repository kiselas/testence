"""Compare unmodified sessions with clocks in a disposable copy of the runner."""

import os
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-71"))
import cycle  # noqa: E402

REV = "3981635"
ARMS = ("base", "probe")
PAIRS = 4


def inject(src):
    # PYTHONPATH is set by session_scale only on its synthetic pytest child.
    # Record times in memory, write only after all of the worker's cases.
    site = src / "sitecustomize.py"
    assert not site.exists()
    site.write_text("import time\nentered_ns = time.time_ns()\n", encoding="utf-8")
    plugin = src / "testence/pytest_plugin.py"
    body = plugin.read_text(encoding="utf-8")

    def add(before, after):
        nonlocal body
        assert body.count(before) == 1, before
        body = body.replace(before, after)

    add(
        "import hashlib",
        """import time as _wall
import sitecustomize as _site
_points = {"site": _site.entered_ns, "plugin": _wall.time_ns()}
_plans = []
_nodes = {}
import hashlib""",
    )
    add(
        "from testence import __version__",
        """_points["deps"] = _wall.time_ns()
from testence import __version__""",
    )
    add(
        "from testence.triage.heal import propose",
        """from testence.triage.heal import propose
_points["imports"] = _wall.time_ns()""",
    )
    add(
        '    config.addinivalue_line(\n        "markers",\n        "testence_parallel:',
        """    _points["configure"] = _wall.time_ns()
    config.addinivalue_line(
        "markers",
        "testence_parallel:""",
    )
    add(
        "    _plan_schedule(config)",
        """    _plan_schedule(config)
    _points["configured"] = _wall.time_ns()""",
    )
    add(
        '    node.workerinput["testence_record"] =',
        """    _nodes[node.workerinput["workerid"]] = _wall.time_ns()
    node.workerinput["testence_record"] =""",
    )
    add(
        "        state = _new_lifecycle(session.config)",
        """        _points["session"] = _wall.time_ns()
        state = _new_lifecycle(session.config)
        _points["started"] = _wall.time_ns()""",
    )
    add(
        "    plan = load_plan(candidate)",
        """    tick = _wall.perf_counter_ns()
    plan = load_plan(candidate)
    _plans.append(_wall.perf_counter_ns() - tick)""",
    )
    add(
        "    available_capabilities = (",
        """    _points["modify"] = _wall.time_ns()
    available_capabilities = (""",
    )
    add(
        "    _apply_testplan(config, items)",
        """    _apply_testplan(config, items)
    _points["modified"] = _wall.time_ns()""",
    )
    add(
        '    state.writer.emit(\n        "collection.end",',
        """    _points["emit"] = _wall.time_ns()
    state.writer.emit(
        "collection.end",""",
    )
    add(
        "        _close_lifecycle(state, exitstatus)",
        """        _close_lifecycle(state, exitstatus)
        import json
        path = Path(os.environ["TESTENCE_RUNS_ROOT"]).parent
        name = state.writer.worker or "main"
        with (path / f"clock-{name}.json").open("x", encoding="utf-8") as file:
            json.dump(dict(times=_points, plans=_plans, nodes=_nodes), file)""",
    )
    body += '\n_points["loaded"] = _wall.time_ns()\n'
    plugin.write_bytes(body.encode())


def archive(root):
    for arm in ARMS:
        path = root / arm
        path.mkdir()
        file = path / "src.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", "--output=" + str(file), REV, "src"], check=True
        )
        with zipfile.ZipFile(file) as data:
            assert data.comment.decode().startswith(REV)
            data.extractall(path)
    inject(root / "probe/src")


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        archive(root)
        cycle.scoped.REVS = dict.fromkeys(ARMS)
        cycle.scoped.PAIRS = PAIRS
        cycle.scoped.compare(root, script=__file__)
    else:
        rev, name, n, fault = sys.argv[2:]
        assert rev in ARMS and int(n) == 32 and fault == "clean"
        cycle.trial.prepare = cycle.prepare
        cycle.trial.cell(root, rev, name, int(n), fault)
