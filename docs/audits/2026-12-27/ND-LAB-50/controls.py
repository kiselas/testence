"""Known timelines and rejected faults in copies of the receipt."""

import sys
from copy import deepcopy
from pathlib import Path

from report import partition, read, unpack


def timelines():
    row = dict(down=400, pressed=[400, 406], seek=15, states=370)
    frame = [455, 470, 490]
    # The first gap starts at 100. Down at 500 falls between 400 and 406
    # on the click's own scale. The conservative window is [115.5,478.5].
    clock = dict(start=100, down=500, frames=frame, timers=list(range(108, 500, 8)))
    partition(row, clock)
    assert row["frame_gap"] == 355 and row["overlap"] == 339.5
    assert row["timer_inside"] == 8 and row["ticks"] == 44
    partition(row, dict(clock, timers=frame))
    assert row["timer_inside"] == 355 and row["ticks"] == 0
    partition(row, dict(clock, frames=[120, 130, 480, 490], timers=[120, 130, 480, 490]))
    assert row["frame_at"] == 30 and row["frame_gap"] == 350 and row["overlap"] == 348.5
    # The last callbacks after pointerdown are excluded.
    partition(row, dict(clock, frames=[120, 130, 480, 490, 501], timers=[105, 502]))
    assert row["frame_gap"] == 350 and row["timer_gap"] == 395
    print("known timelines passed")


def damage(root):
    event = read(root / "spin/node-gw0.json")["frames"][0]
    unpack(event, "spin")
    for slot, bad in (
        (0, 54),
        (1, None),
        (3, 18),
        (4, 1),
        (5, 0),
        (6, 0),
        (7, -1),
        (7, 1.5),
        (8, float("nan")),
        (8, event[4] + 1),
        (-1, 0),
    ):
        clone = deepcopy(event)
        clone[-1][slot] = bad
        try:
            unpack(clone, "spin")
        except AssertionError:
            print("rejected", slot, bad)
        else:
            raise AssertionError((slot, bad))
    for k in (1, 2):
        clone = deepcopy(event)
        clone[k] = False
        try:
            unpack(clone, "spin")
        except AssertionError:
            print("rejected flag", k)
        else:
            raise AssertionError(k)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    timelines()
    damage(Path(sys.argv[1]))
