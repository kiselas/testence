"""Replay a synthetic UI case with old and current static field tables."""

import importlib
import json
import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from testence.evidence import EvidenceWriter

rules = importlib.import_module("testence.evidence.sanitize")
IDENTITY = "project_id case_id variant_id attempt_id run_id proof_id parameters".split()
ENVELOPE = set(IDENTITY + "kind seq event_id v worker ts run test".split())


def prepare(root):
    sys.path.insert(0, str(root))
    import old_sanitize as old

    previous = old._ORDINARY_FIELDS
    current = rules._ORDINARY_FIELDS
    assert previous < current and len(current - previous) == 19
    return previous, current


def sample(root):
    file = root / "control2/source/run.jsonl"
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    selected = [r for r in rows if r["test"] == "ok-0-0-0"]
    assert len(selected) == 104
    return selected


def differential(root):
    import old_sanitize as old

    names = sorted(rules._ORDINARY_FIELDS - old._ORDINARY_FIELDS)
    data = sample(root)
    secret = "sample-value&42"
    for field in names:
        data.extend(
            [
                {field: secret},
                {field: {"authToken": "synthetic", "inner": [secret, "a@example.org"]}},
                {field: '{"password":"private"}'},
                {"field": "password", field: "private"},
                {"text": f"{field}='private'"},
                {"text": f"https://example.invalid/?{field}=private"},
                {"name": field, "value": secret},
                {field + "Token": "private"},
            ]
        )
    count = 0
    for config in (
        {},
        {"keys": names},
        {"allow_keys": names},
        {"pii": ["email"], "url_params": names},
    ):
        left, right = [module.RedactionPolicy.from_config(config) for module in (old, rules)]
        for secrets in ((), (secret,)):
            for item in data:
                a = old.sanitize(item, policy=left, secrets=secrets)
                b = rules.sanitize(item, policy=right, secrets=secrets)
                assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)
                count += 1
    print("equal redactions", count)


def compare(root, tables, bound):
    rows = sample(root)
    inputs = [(r["kind"], {k: v for k, v in r.items() if k not in ENVELOPE}) for r in rows]
    identity = {k: rows[0][k] for k in IDENTITY}
    name = rows[0]["test"]
    times = [[], []]
    folder = root / ("bound" if bound else "direct")
    folder.mkdir()
    with EvidenceWriter(folder, run_id="source", worker="", project_id="synthetic") as w:
        if bound:
            w.bind_test(name, identity=identity, claims=["unit"])
        for i in range(-2, 20):
            first = (i + i // 2) % 2
            for arm in (first, 1 - first):
                with patch.object(rules, "_ORDINARY_FIELDS", tables[arm]):
                    start = perf_counter_ns()
                    for kind, payload in inputs:
                        w.emit(kind, name, **payload)
                    elapsed = (perf_counter_ns() - start) / 1e6
                if i >= 0:
                    times[arm].append(elapsed)
        lines = w.path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 44 * len(rows)
        for i, line in enumerate(lines):
            actual = json.loads(line)
            expected = rows[i % len(rows)].copy()
            expected.update(seq=i + 1, event_id=f"controller:{i + 1}", ts=actual["ts"])
            if bound:
                expected.update(claims=["unit"], assertions=[])
            assert actual == expected and actual["ts"]
    assert w.path.read_text(encoding="utf-8").splitlines() == lines
    a, b = times
    delta = [y - x for x, y in zip(a, b, strict=True)]
    print(
        folder.name,
        len(lines),
        "median/p95 ms",
        [
            [round(median(v), 3), round(quantiles(v, n=20, method="inclusive")[-1], 3)]
            for v in times
        ],
        "paired",
        round(median(delta), 3),
        "total %",
        round(100 * sum(delta) / sum(a), 2),
        "faster",
        sum(v < 0 for v in delta),
    )
    (folder / "times.json").write_text(json.dumps(times), encoding="utf-8")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    tables = prepare(root)
    differential(root)
    for bound in (False, True):
        compare(root, tables, bound)
