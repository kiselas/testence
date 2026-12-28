"""Run 32 unchanged UI orders per cell with or without an Allure plan."""

import json
import os
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-72"))
from measure import PAIRS, cycle  # noqa: E402


def compare(folder, revs):
    folder.mkdir()
    if folder.name == "plan":
        nodes = [{"selector": f"test_save.py::test_save[{n}]"} for n in reversed(range(32))]
        spec = folder / "selection.json"
        spec.write_text(json.dumps(dict(version="1.0", tests=nodes)))
        os.environ["ALLURE_TESTPLAN_PATH"] = str(spec)
    else:
        assert folder.name == "plain"
        os.environ.pop("ALLURE_TESTPLAN_PATH", None)
    cycle.scoped.REVS = revs
    cycle.scoped.PAIRS = PAIRS
    cycle.scoped.compare(folder, script=__file__)

    from report import scan

    times = json.loads((folder / "times.json").read_bytes())
    ref = None
    changes = []
    rows = {}
    for i in range(PAIRS):
        pair = []
        for rev in revs:
            name = f"p{i}-{rev}"
            identity, data = scan(folder, name, False)
            if ref is None:
                ref = identity
            assert ref == identity
            rows[name] = dict(data["row"], process=times[name] * 1000)
            pair.append(rows[name])
        a, b = pair
        changes.append({k: round(b[k] - a[k], 3) for k in a})
        print(i, changes[-1])
    print("median", {k: round(median(r[k] for r in changes), 3) for k in changes[0]})
    (folder / "summary.json").write_text(json.dumps(dict(identity=ref, rows=rows, changes=changes)))
    if folder.name == "plan":
        assert json.loads((folder.parent / "plain/summary.json").read_bytes())["identity"] == ref


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    revs = {"old": folder.parent / "1317dbc", "new": cycle.trial.ROOT}
    if len(sys.argv) == 2:
        compare(folder, revs)
    else:
        rev, name, n, fault = sys.argv[2:]
        assert ("ALLURE_TESTPLAN_PATH" in os.environ) == (folder.name == "plan")
        cycle.trial.prepare = cycle.prepare
        cycle.trial.cell(folder, revs[rev], name, int(n), fault)
