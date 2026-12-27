"""Account for every Playwright call outside the reviewed steps in this fixture."""

from bisect import bisect_right

START = ["initialize", "launch", "newContext", "newPage"] + ["updateSubscription"] * 4
STOP = ["dispose", "close", "close"]


def check(steps, calls):
    assert len(steps) == 48 * 35 * 2
    edges = [s[3] for s in steps]
    assert edges == sorted(edges)
    expected = [(0, m) for m in START]
    for i in range(1, 49):
        expected.extend([(i * 70, "evaluateExpression")] * 2)
    expected.extend([(len(edges), m) for m in STOP])
    found = []
    for position, (key, method, start, send, end) in enumerate(calls, 1):
        assert type(key) is int and key == position
        slot = bisect_right(edges, start)
        assert start <= send <= end
        if slot:
            assert steps[slot - 1][4] <= start
        # Listener registration replies can arrive during the first navigation.
        if slot == 0 and method == "updateSubscription":
            assert send <= edges[0] and end <= edges[1]
        elif slot < len(edges):
            assert end <= edges[slot]
        if slot % 2 == 0:
            found.append((slot, method))
    assert found == expected


def review(py, node, align):
    steps = py["steps"]
    calls = py["calls"]
    align(py, node)
    check(steps, calls)
    index = next(i for i, row in enumerate(calls) if row[2] >= steps[69][4])
    assert calls[index][1] == "evaluateExpression"
    for change in ("method", "omit", "insert", "straddle", "late", "reuse", "type"):
        left = [row.copy() for row in calls]
        right = [row.copy() for row in node["calls"]]
        for rows in (left, right):
            if change == "method":
                rows[index][1] = "fetch"
            elif change == "omit":
                rows.pop(index)
            elif change == "insert":
                extra = rows[index].copy()
                extra[1] = "evaluateExpression"
                rows.insert(index, extra)
            elif change == "straddle":
                if rows is left:
                    rows[index][4] = steps[70][3] + 1
            elif change == "late":
                if rows is left:
                    rows[4][3] = steps[0][3] + 1
                    rows[4][4] = max(rows[4][3], rows[4][4])
            elif change == "reuse":
                rows[index][0] = rows[index - 1][0]
            else:
                rows[index][0] = float(rows[index][0])
            if change in ("omit", "insert"):
                for i, row in enumerate(rows, 1):
                    row[0] = i
        try:
            align(dict(py, calls=left), dict(node, calls=right))
            check(steps, left)
        except AssertionError:
            continue
        raise AssertionError("accepted " + change)
    print("full trace", len(calls), "rejected 7 changes")
