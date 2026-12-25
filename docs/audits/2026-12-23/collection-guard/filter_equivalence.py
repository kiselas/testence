"""Compare synthetic evidence with the pinned previous sanitizer, including nested data."""

import argparse
import importlib.util
import itertools
import json
import random
import sys
from pathlib import Path


def load(source, name):
    spec = importlib.util.spec_from_file_location(name, source / "testence/evidence/sanitize.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def compare(old, new):
    rng = random.Random(282)
    tokens = [
        "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----",
        "----BEGIN PRIVATE KEY",
        "acme+v1://name:temporary@example.test/path",
        "a@b.io",
        "яa@b.io",
        "Authorization: Digest name=sample",
        "Proxy-Authorization:\tCustom abc",
        "Cookie: alpha=one; beta=two",
        "set-cookie:\u00a0a=b",
        "eyJabcdefgh.abcdefgh.",
        "xoxb-1234567890",
        "ghp_" + "x" * 20,
        "Bearer\u2003abc",
        "Basic\tb",
        "bAsIc\nc",
        "otp=11111",
        "?pin=sample",
        "card 4222222222222",
        "422222222222",
        "+79999999999",
        "1234567890",
        "ß",
        "*",
        "/",
        "=",
        ":",
        "@",
        "SYNTH-&/值",
        "SYNTH-%26%2F%E5%80%BC",
        "expected",
        "plain",
        " \n",
        "",
        '{"password":"sample"}',
        '{"name":"Authorization","value":"sample"}\n{"ok":1}',
        "public-menu.ru.core-140",
        "sha256:" + "a" * 64,
        "https://a.example.test?%74oken=sample",
    ]
    configs = [
        {},
        {
            "keys": ["expected", "otp", "display_name", "statement"],
            "url_params": ["pin"],
            "pii": ["phone", "email"],
        },
        {"allow_keys": ["token"], "keys": ["id", "name", "capabilities"], "pii": ["email"]},
    ]
    policies = [
        (old.RedactionPolicy.from_config(c), new.RedactionPolicy.from_config(c)) for c in configs
    ]
    keys = [
        "expected",
        "otp",
        "display_name",
        "statement",
        "claim_statements",
        "path",
        "schema",
        "url",
        "risk",
        "owner",
        "requirements",
        "capabilities",
        "token",
        "id",
        "plain",
        "value",
    ]
    count = 0
    for i, parts in enumerate(
        itertools.chain(
            itertools.product(tokens, repeat=2),
            (rng.choices(tokens, k=rng.randrange(1, 8)) for _ in range(12000)),
        )
    ):
        value = rng.choice(("", " ", "\n", "=", ":", "/", "@", "☃")).join(parts)
        limit = rng.choice((0, 5, 12, 13, 16, 24, 64, 16384))
        secrets = rng.choice(
            (
                (),
                ("SYNTH-&/值",),
                ("expected", "sample", "abcde"),
                ("SYNTH-&/值",) + tuple(f"session-{k}" for k in range(40)),
            )
        )
        for old_policy, new_policy in policies:

            def check(module, policy):
                options = dict(secrets=secrets, policy=policy, limit=limit)
                return (
                    module.sanitize_text(value, **options),
                    module.sanitize(
                        {
                            keys[i % len(keys)]: value,
                            "field": keys[(i + 3) % len(keys)],
                            "actual": value,
                        },
                        **options,
                    ),
                )

            assert check(old, old_policy) == check(new, new_policy), i
            count += 1
    print("equal", count, "pairs of text and object results", flush=True)


def manifests(root):
    reference = None
    seen = set()
    for line in (root / "summary.jsonl").read_text(encoding="utf-8").splitlines():
        trial = json.loads(line)
        path = root / f"{trial['pair']}-{trial['arm']}" / "runs" / trial["run"]
        assert trial["run"] not in seen
        seen.add(trial["run"])
        doc = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        assert doc["status"] == "complete" and doc["selected_count"] == len(doc["selected"]) == 166
        (collection,) = [
            e
            for line in (path / "run.jsonl").read_text(encoding="utf-8").splitlines()
            if (e := json.loads(line))["kind"] == "collection.end"
        ]
        assert sum(a["required"] for c in collection["cases"] for a in c["assertions"]) == 3238
        fields = (doc["selected"], collection["cases"], collection["nodeids"])
        if reference is None:
            reference = fields
        assert reference == fields, trial["run"]
    assert len(seen) >= 18
    print("manifests", len(seen), "equal", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("old", "new", "trace"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    compare(load(args.old, "baseline"), load(args.new, "candidate"))
    manifests(args.trace)
