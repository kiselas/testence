"""Reject crossed clocks, fictitious gestures and missing receipts."""

import sys
from copy import deepcopy
from pathlib import Path

from trace81 import bind_frame, measure, records


def interval():
    mouse = [[0, "", t] for t in (218, 220, 230)]
    receipt = [234, True, True, 121, 132, [0, 3, 5, 15, 116, 20, 90, 122]]
    # Offset of page timestamps in Node time: [98.8, 102.2].
    # Gap after frame 15 and before frame 116: [117.2, 214.8].
    hit = bind_frame(receipt, mouse, (110, 217), (10, 11), [115, 150, 216])
    assert abs(hit["frame_gap"] - 97.6) < 0.001
    assert abs(hit["frame_lo"] - 128.2) < 0.001
    assert abs(hit["frame_hi"] - 224.8) < 0.001
    assert hit["page_ticks"] == 2 and hit["node_ticks"] == 1
    # Delayed console receipt makes a large gap impossible to guarantee.
    receipt[0] += 150
    hit = bind_frame(receipt, mouse, (110, 217), (10, 11), [115, 150, 216])
    assert hit["frame_gap"] == hit["page_ticks"] == hit["node_ticks"] == 0


def corrupt(source, label):
    py, node, clock = deepcopy(source)
    entry = node["frames"][0]
    if label == "rpc":
        py["calls"][0][0] += 1000000
    elif label == "clock":
        node["calls"][0][3] += 1000000
    elif label == "input":
        next(row for row in node["cdp"] if row[4] == "mousePressed")[4] = "mouseMoved"
    elif label == "state":
        next(row for row in node["cdp"] if row[4] == "checkElementStates")[5] = True
    elif label == "untrusted":
        entry[1] = False
    elif label == "hidden":
        entry[2] = False
    elif label == "timestamp":
        entry[0] = 0
    elif label == "missing":
        node["frames"].pop()
    else:
        raise ValueError(label)
    try:
        list(measure(py, node, clock))
    except (ValueError, AssertionError):
        return
    raise AssertionError(f"accepted {label}")


if __name__ == "__main__":
    assert __debug__
    interval()
    total = 0
    for i in range(4):
        source = records(Path(sys.argv[1]), f"gw{i}")
        assert list(measure(*source))
        for label in (
            "rpc",
            "clock",
            "input",
            "state",
            "untrusted",
            "hidden",
            "timestamp",
            "missing",
        ):
            corrupt(source, label)
            total += 1
    print("rejected", total)
