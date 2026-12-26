"""Cross the observation start with the real input, keeping the browser and writer fixed."""

import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "2026-12-26" / "ND-LAB-25"), str(HERE.parent / "ND-LAB-26")]
import beats  # noqa: E402
import receipts  # noqa: E402

browser = beats.capture.browser
cycle = browser.cycle
clock = beats.capture.clock
STAMPS = b"""<script>
window.actions=[];
for(const kind of ["input","click","submit"])
    document.addEventListener(kind,e=>{
        if(kind!=="click" || e.target.tagName==="BUTTON")
            actions.push([e.type,performance.now(),e.isTrusted]);
    },true);
</script>"""


def measure(root, label, size, count, treatments):
    assert size in (2, 100) and count in (30, 60)
    assert len(treatments) == 2 and set(treatments) <= {
        "free",
        "before",
        "after",
        "idle-before",
        "idle-after",
        "quiet-before",
        "quiet-after",
    }
    assert label.startswith("tasks") and label.endswith("Wire")
    original = cycle.run
    table = browser.rules._ORDINARY_FIELDS

    def timed(context, direction, i, arm, fault):
        mode = treatments[arm]
        gap = []
        delay = {"idle": 1.25, "quiet": 1.7}.get(mode.split("-")[0], 0.14)

        def pause(method):
            def wrapped(*args, **kwargs):
                result = method(*args, **kwargs)
                gap.append(clock())
                time.sleep(delay)
                gap.append(clock())
                return result

            return wrapped

        actions = cycle.form.Actions
        if mode == "free":
            row = original(context, direction, i, arm, fault)
        else:
            name = "goto" if mode.endswith("before") else "fill"
            with patch.object(actions, name, pause(getattr(actions, name))):
                row = original(context, direction, i, arm, fault)
            assert len(gap) == 2 and gap[1] - gap[0] >= delay * 1000 - 1
        row.update(mode=mode, pause=gap, previews=count)
        return row

    assert cycle.EXTRA.count(b"i<30;") == 1
    assert beats.OBSERVE.count("times:{") == 1
    with (
        patch.object(cycle, "COUNT", count),
        patch.object(cycle, "EXTRA", cycle.EXTRA.replace(b"i<30;", b"i<60;")),
        patch.object(cycle, "run", timed),
        patch.object(browser, "prepare", return_value=(table, table)),
        patch.object(beats, "MONITOR", beats.MONITOR + STAMPS),
        patch.object(beats, "OBSERVE", beats.OBSERVE.replace("times:{", "times:{actions:actions,")),
    ):
        beats.measure(root, label, size)
        receipts.challenge(root / label)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(
        Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:]
    )
