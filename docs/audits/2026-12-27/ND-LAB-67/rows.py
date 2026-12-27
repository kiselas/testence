"""Audit S8-468's unmodified scenarios and bracket the remount timer on the host."""

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch


def check(path, expected, fields):
    seen = set()
    assertions = []
    current = None
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if event["kind"] == "test.start":
                assert current is None
                current = event["test"]
                assert current not in seen
                seen.add(current)
            elif event["kind"] == "assertion":
                assert event["test"] == current and current is not None
                assertions.append(event)
            elif event["kind"] == "test.end":
                assert current == event["test"] and len(assertions) == 3
                assert [e["assertion_id"] for e in assertions] == list(fields)
                assert event["status"] == ("passed" if current.startswith("trial-") else "failed")
                for e in assertions:
                    key = e["assertion_id"]
                    assert (e["oracle_kind"], e["claim_id"], e["step"]) == ("ui", "reward", "s1")
                    target = fields[key].describe()
                    want = dict(together="offer", target=target)
                    if key == "available":
                        want.update(check="expect_enabled", enabled=True)
                    else:
                        want.update(
                            check="expect_text",
                            text={"status": "Ready", "caption": "Use"}[key],
                            exact=True,
                            unique=True,
                        )
                    assert e["expected"] == want
                    defect = None
                    if current.startswith("duplicate-") and key in ("caption", "available"):
                        defect = "ambiguous"
                    if current.startswith("mismatch-") and key == "available":
                        defect = "mismatch"
                    assert e["outcome"] == ("failed" if defect else "passed")
                    if defect:
                        assert e["actual"] == {"error": defect}
                    elif key == "available":
                        assert e["actual"] == want
                    else:
                        assert e["actual"] == dict(target=target, matched=True, unique=True)
                assertions.clear()
                current = None
    assert current is None and seen == expected


def run(root, name):
    base = root / "367ef28"
    sys.path[:0] = [str(base / "src"), str(base / "docs/audits/2026-12-23/together")]
    import measure
    import pressure
    import remount
    from playwright.sync_api import Page

    import testence

    assert Path(testence.__file__).resolve().parent.parent == base / "src"
    if name == "pressure":
        module = pressure
        expected = {
            f"{'duplicate' if i < 24 else 'mismatch'}-{m}-{i}"
            for i in range(29)
            for m in ("baseline", "burst")
        }
        sys.argv = [__file__]
    else:
        module = remount
        expected = {f"trial-{i}-{m}" for i in range(130) for m in ("baseline", "cap12", "burst")}
        sys.argv = [__file__, "--burst", "--seed", str(int(name))]
    verify = module.verify

    def checked(path):
        count = verify(path)
        assert count == len(expected)
        check(path, expected, measure.FIELDS)
        return count

    windows = []
    evaluate = Page.evaluate
    trial = remount.trial

    def timed(page, script, *args, **kwargs):
        if script == remount.REPLACE:
            start = time.perf_counter_ns()
            result = evaluate(page, script, *args, **kwargs)
            windows.append([start, time.perf_counter_ns()])
            return result
        return evaluate(page, script, *args, **kwargs)

    def done(*args):
        result = trial(*args)
        if windows and len(windows[-1]) == 2:
            windows[-1].append(time.perf_counter_ns())
        return result

    with (
        patch.object(module, "verify", checked),
        patch.object(Page, "evaluate", timed),
        patch.object(remount, "trial", done),
    ):
        module.main()
    if name != "pressure":
        assert len(windows) == 330
        (root / f"{name}-windows.json").write_text(json.dumps(windows))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
