"""Join synthetic server and CDP timings, retaining both reuse flags and socket IDs."""

import json
import runpy
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from transport import HERE, witness

phases = witness.phases
previous = runpy.run_path(str(HERE.parent / "ND-LAB-35/matrix.py"))
summary = witness.controls.checks.summary


def length(row):
    fields = {f"unit{i}": "шт" for i in range(row["n"])}
    fields[row["key"]] = f"box {row['direction']} {row['i'] + 1} {row['fault']}"
    return len(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode())


def join(cases, server, net, py, node, policy, reverse):
    assert policy in ("pair", "close", "pad", "html", "base")
    _, hi = phases.align(py, node)
    marks = {(case, step, kind): t for case, step, kind, t, _ in py["steps"]}
    assert len(cases) == 48 and len(server) == 142 and len(net) == 96
    lower = []
    upper = []
    links = {}
    seen = set()
    times = {}
    line = iter(server)
    for row, doc, post, fetch in zip(cases, net[::2], net[1::2], node["fetches"], strict=True):
        name = row["case"]
        assert name not in times
        v = row["arm"] ^ reverse
        assert type(row["variant"]) is int and v == row["variant"]
        events = [next(line), next(line)]
        if row["fault"] != "wrong-ui":
            events.append(next(line))
        proto = (
            "HTTP/1.1" if policy in ("pair", "close") and (v or policy == "close") else "HTTP/1.0"
        )
        for e, kind in zip(events, ["doc", "post", "read"][: len(events)], strict=True):
            assert (e["name"], e["kind"], e["verb"]) == (
                name,
                kind,
                "POST" if kind == "post" else "GET",
            )
            assert type(e["variant"]) is int and e["variant"] == v
            assert e["protocol"] == ("HTTP/1.0" if kind == "read" else proto)
            assert type(e["length"]) is int and e["length"] == (
                length(row) + (1560 * v if policy == "pad" else 0) if kind == "post" else 0
            )
            assert (
                e["begin"] <= e["accepted"] <= e["setup"] <= e["read"] <= e["line"] <= e["parsed"]
            )
            assert type(e["connection"]) is int and type(e["number"]) is int
            stamp = (e["connection"], e["number"])
            assert stamp not in seen and e["number"] in (1, 2)
            seen.add(stamp)
        get, save = events[:2]
        same = get["connection"] == save["connection"]
        assert get["number"] == 1 and save["number"] == 1 + int(same)
        assert not same or (v == 1 and policy in ("pair", "close"))
        if policy == "pad":
            assert type(save["padding"]) is int and save["padding"] == 1560 * v
        if same:
            assert get["parsed"] <= save["read"]
            for field in ("begin", "accepted", "setup"):
                assert get[field] == save[field]
        if len(events) == 3:
            assert events[2]["connection"] not in (save["connection"], get["connection"])
            assert events[2]["number"] == 1
            assert events[2]["line"] >= marks[name, "s35", "step.end"]
        for api, e, kind, step in ((doc, get, "Document", "s1"), (post, save, "Fetch", "s34")):
            assert (api["name"], api["kind"], api["verb"]) == (name, kind, e["verb"])
            assert api["protocol"] == proto.lower() and api["status"] == 200
            assert type(api["id"]) is int and type(api["reused"]) is bool
            assert links.setdefault(api["id"], e["connection"]) == e["connection"]
            if api["reused"]:
                assert api["connect"] == api["connected"] == -1
            else:
                assert 0 <= api["connect"] <= api["connected"] <= api["send"]
            assert 0 <= api["send"] <= api["sent"] <= api["headers"]
            origin = api["origin"]
            assert api["start"] <= api["end"] and origin + api["headers"] <= api["end"] + 0.001
            # The UI action precedes the request. The server parses before
            # returning its headers. The driver receives events after Chromium.
            lower.extend(
                [
                    marks[name, step, "step.start"] - api["start"],
                    e["parsed"] - origin - api["headers"],
                ]
            )
            upper.extend(
                [
                    api["observed"] + hi - api["start"],
                    api["reported"] + hi - api["end"],
                    e["line"] - origin - api["send"],
                ]
            )
        assert (doc["id"] == post["id"]) == same and (not same or post["reused"])
        assert fetch[2:] == [post[k] for k in ("send", "sent", "headers")]
        stamp, entry, done = py["posts"][name]
        assert save["line"] <= stamp <= save["parsed"] <= entry <= done
        assert fetch[0] >= post["observed"] and fetch[1] >= post["reported"]
        lower.append(entry - post["origin"] - post["headers"])
        times[name] = dict(
            same=same,
            reused=post["reused"],
            sent=post["origin"] + post["sent"],
            accept=save["accepted"],
            setup=save["setup"] - save["accepted"],
            read=save["read"],
            parsed_line=save["line"],
            upload=post["sent"] - post["send"],
            body=save["length"],
        )
        if policy != "pair":
            assert entry <= save["body_begin"] <= save["body_end"] <= save["response"] <= done
            lower.append(save["response"] - post["origin"] - post["headers"])
            times[name].update(
                read_body=save["body_end"] - save["body_begin"],
                application=save["response"] - save["body_end"],
                write=done - save["response"],
            )
    assert next(line, None) is None and len(links) == len(set(links.values()))
    left, right = max(lower), min(upper)
    assert left <= right, (left, right)
    for t in times.values():
        sent = t["sent"] + (left + right) / 2
        t["accept_delta"] = t["accept"] - sent
        t["read_delta"] = t["read"] - sent
        t["to_line"] = t["parsed_line"] - sent
        t["pending"] = t["parsed_line"] - max(t["read"], sent)
    return times, (left, right)


def analyze(path, size, reverse):
    cases = phases.lines(path / "cycles.jsonl")
    server, net, py, node = [
        phases.read(path / name)
        for name in ("server.json", "network.json", "python.json", "driver.json")
    ]
    policy = path.parent.name
    times, bounds = join(cases, server, net, py, node, policy, reverse)
    print(path, "offset ms", bounds)
    edits = (
        (
            "missing",
            "variant",
            "size",
            "serial",
            "order",
            "swap",
            "method",
            "clock",
            "flag",
            "api",
            "sent",
            "request-index",
            "connection",
            "connect",
        )
        + (("body",) if policy != "pair" else ())
        + (("padding",) if policy == "pad" else ())
    )
    for kind in edits:
        left, right = deepcopy(server), deepcopy(net)
        if kind == "missing":
            left.pop(1)
        elif kind == "variant":
            left[1]["variant"] = not left[1]["variant"]
        elif kind == "size":
            left[1]["length"] += 1
        elif kind == "serial":
            left[1]["connection"] = left[2]["connection"]
        elif kind == "order":
            left[1]["setup"] = left[1]["begin"] - 1
        elif kind == "swap":
            right[0], right[1] = right[1], right[0]
        elif kind == "method":
            right[1]["verb"] = "GET"
        elif kind == "clock":
            right[1]["origin"] -= 5000
        elif kind == "flag":
            right[1]["reused"] = 1
        elif kind == "api":
            left[2]["connection"] = left[1]["connection"]
        elif kind == "request-index":
            left[0]["number"] = 2
        elif kind == "connection":
            right[1]["id"] = right[0]["id"] if right[1]["id"] != right[0]["id"] else -2
        elif kind == "connect":
            right[1]["connected"] = 99999
        elif kind == "padding":
            left[1]["padding"] += 1
        elif kind == "body":
            left[1]["body_end"] = left[1]["body_begin"] - 1
        else:
            right[1]["sent"] += 1
        try:
            join(cases, left, right, py, node, policy, reverse)
        except (AssertionError, ValueError, StopIteration):
            continue
        raise AssertionError("accepted " + kind)
    print("rejected", len(edits), "network mutations")
    proof, batch = previous["previous"]["analyze"](path, size, reverse, False)
    previous["reconcile"](path, batch)
    for row in batch:
        row.update(times[row["case"]])
    return proof, batch


def report(rows):
    a, b = ([r for r in rows if r["variant"] == v] for v in (0, 1))
    assert all(x["case"][:-1] == y["case"][:-1] for x, y in zip(a, b, strict=True))
    fields = (
        "goto",
        "checks",
        "click",
        "saved",
        "upload",
        "wait",
        "server",
        "to_line",
        "pending",
        "cycle",
    )
    if "read_body" in rows[0]:
        fields += ("read_body", "application", "write")
    for k in fields:
        left, right = ([r[k] for r in part] for part in (a, b))
        diff = [y - x for x, y in zip(left, right, strict=True)]
        print(
            "diff",
            k,
            summary(left),
            summary(right),
            round(median(diff), 3),
            sum(d < 0 for d in diff),
            round(100 * sum(diff) / sum(left), 2),
        )
    for v, part in enumerate((a, b)):
        print(
            "group",
            v,
            len(part),
            "same",
            sum(t["same"] for t in part),
            "reused",
            sum(t["reused"] for t in part),
        )
        if "read_body" in part[0]:
            print(
                "body",
                v,
                "over 50ms",
                sum(t["read_body"] >= 50 for t in part),
                "maximums",
                {
                    k: round(max(r[k] for r in part), 3)
                    for k in ("read_body", "application", "write")
                },
            )
        for subset in (part, [r for r in part if r["wait"] >= 300]):
            if subset:
                print(
                    "post",
                    v,
                    len(subset),
                    "all" if subset is part else "slow",
                    {
                        k: round(median(r[k] for r in subset), 3)
                        for k in (
                            "accept_delta",
                            "setup",
                            "read_delta",
                            "pending",
                            "to_line",
                            "server",
                            "wait",
                            "saved",
                        )
                    },
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    for n in sys.argv[2:]:
        size = int(n)
        proof = None
        rows = []
        for reverse in (0, 1):
            current, samples = analyze(root / f"aa{size}-{reverse}Wire", size, reverse)
            if proof is not None:
                assert current == proof
            proof = current
            rows.extend(samples)
        print("combined", root.name, size, len(proof), "records", len(rows), "cycles")
        report(rows)
