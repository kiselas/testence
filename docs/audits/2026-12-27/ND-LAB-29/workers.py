"""Exercise the same disk paths in distinct xdist processes without launching browsers."""

import json
import os
import time
from pathlib import Path

from bench import FingerprintStore, baseline, item, prepare, row


def barrier(root, label, owner, workers):
    # The root is fresh for each run. Each process can publish only one marker per stage.
    (root / f"{label}-{owner}").touch(exist_ok=False)
    deadline = time.monotonic() + 30
    while not all((root / f"{label}-{i}").exists() for i in range(workers)):
        if time.monotonic() >= deadline:
            raise TimeoutError(label)
        time.sleep(0.02)


def test_disjoint_changes_under_xdist(request):
    data = request.config.workerinput
    workers = int(data["workercount"])
    assert workers in (2, 4)
    name = data["workerid"]
    owner = int(name.removeprefix("gw"))
    root = Path(os.environ["LAB29_OUTPUT"]).resolve()
    work = root / f"workers{workers}"
    work.mkdir(exist_ok=True)
    (work / f"{name}.pid").write_text(str(os.getpid()), encoding="utf-8")
    before = baseline(root)
    for label, factory in (("original", before), ("revised", FingerprintStore)):
        path = work / f"{label}.json"
        seed = prepare(1000)
        if not owner:
            with path.open("x", encoding="utf-8") as f:
                json.dump(seed, f, ensure_ascii=False)
        barrier(work, label + "-seed", owner, workers)
        for stage in (1, 2):
            store = factory(path, worker=name)
            barrier(work, f"{label}-{stage}-open", owner, workers)
            for n in range(48 * (stage - 1), 48 * (stage - 1) + 96):
                if (n + stage - 1) % workers == owner:
                    test, target, fp = item(n, stage)
                    store.record(test, "save", target, fp)
                key, entry = row(n, stage)
                seed[key] = entry
            store.flush()
            barrier(work, f"{label}-{stage}-flush", owner, workers)
        if not owner:
            pids = {int((work / f"gw{i}.pid").read_text()) for i in range(workers)}
            assert len(pids) == workers
            files = list(work.glob(label + ".gw*.json"))
            assert len(files) == workers
            volume = sum(p.stat().st_size for p in files)
            serial = factory(path, worker="")
            serial.record("fold", "finish", "done", {"text": "done"})
            serial.flush()
            assert not any(p.exists() for p in files)
            actual = json.loads(path.read_text(encoding="utf-8"))
            assert actual.pop("fold::finish") == {"target": "done", "fingerprint": {"text": "done"}}
            assert actual.keys() == seed.keys()
            wrong = sum(entry != actual[k] for k, entry in seed.items())
            expect = 144 - 144 // workers if label == "original" else 0
            assert wrong == expect
            (work / f"{label}.txt").write_text(
                f"{label} workers={workers} bytes={volume} stale={wrong}\n", encoding="utf-8"
            )
