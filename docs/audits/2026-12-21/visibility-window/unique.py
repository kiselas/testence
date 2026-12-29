"""Time the stricter bound text read with exactly the same additional UI proofs."""

import argparse
import json
import tempfile
from pathlib import Path

from probe import tick
from row_actions import POST, SETUP
from rows import LIST, OWNER, PAGE, TARGETS, task

from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

ARMS = ("ordinary", "unique")
OWNERS = {"within": LIST, "heading": OWNER}


def read(ex, state, unique):
    ex.expect_text(state, "Ready", unique=unique, assertion_id="ready", claim_id="state")


def guards(ex, owner, state):
    ex.expect_visible(owner, assertion_id="one-row", claim_id="identity")
    ex.expect_visible(state, assertion_id="one-state", claim_id="state")


def validate(writer, unique, expected):
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    checks = [e for e in events if e["kind"] == "assertion"]
    assert [
        (e["assertion_id"], e["claim_id"], e["oracle_kind"], e["outcome"]) for e in checks
    ] == expected
    ready = checks[0]
    assert ready["expected"].get("unique", False) is unique
    if ready["outcome"] == "passed":
        assert ready["actual"].get("unique", False) is unique
    else:
        assert "unique" not in ready["actual"]


PASSED = [
    ("ready", "state", "ui", "passed"),
    ("one-row", "identity", "ui", "passed"),
    ("one-state", "state", "ui", "passed"),
]


def controls(engine, page):
    for name, owner in OWNERS.items():
        state = TARGETS[name][1]
        for mode in ("replace", "duplicate", "two_states", "neighbor"):
            assert page.evaluate(PAGE, [4, 1]) == 4
            page.evaluate(SETUP, mode)
            with tempfile.TemporaryDirectory() as directory:
                writer = EvidenceWriter(Path(directory), worker="")
                try:
                    ex = Actions(engine, writer, "refresh")
                    ex.expect_text(state, "Pending", unique=True)
                    ex.click(Target("role", "button", name="Refresh", within=owner))
                    try:
                        read(ex, state, True)
                    except StepFailed as exc:
                        if mode == "neighbor":
                            assert isinstance(exc.__cause__, AssertionError)
                            outcome = "failed"
                        else:
                            assert mode in ("duplicate", "two_states")
                            depth = 1 if mode == "duplicate" else 0
                            assert f"ambiguous text target at depth {depth}" in str(exc)
                            outcome = "inconclusive"
                        expected = [("ready", "state", "ui", outcome)]
                    else:
                        assert mode == "replace"
                        guards(ex, owner, state)
                        expected = PASSED
                finally:
                    writer.close()
                assert page.evaluate(POST, mode)
                validate(writer, True, expected)
        # Deterministic race. The original chosen row stays Pending.
        # The only Ready report vanishes before the next check.
        for unique in (False, True):
            assert page.evaluate(PAGE, [4, 1]) == 4
            page.evaluate("""() => {
                window.extra=chosen.cloneNode(true);
                statusNode.textContent="Pending";
                list.append(extra);
            }""")
            with tempfile.TemporaryDirectory() as directory:
                writer = EvidenceWriter(Path(directory), worker="")
                try:
                    ex = Actions(engine, writer, "race")
                    try:
                        read(ex, state, unique)
                    except StepFailed as exc:
                        assert unique and "ambiguous text target at depth 1" in str(exc)
                        expected = [("ready", "state", "ui", "inconclusive")]
                    else:
                        assert not unique
                        page.evaluate("extra.remove()")
                        guards(ex, owner, state)
                        expected = PASSED
                finally:
                    writer.close()
                assert page.evaluate("statusNode.innerText==='Pending'")
                validate(writer, unique, expected)
        print(name, "click and race controls passed", flush=True)


def measure(engine, cdp, name, arm):
    owner = OWNERS[name]
    state = TARGETS[name][1]
    unique = arm == "unique"
    with tempfile.TemporaryDirectory() as directory:
        writer = EvidenceWriter(Path(directory), worker="")
        try:
            ex = Actions(engine, writer, "ready")
            before = task(cdp)
            start = tick()
            read(ex, state, unique)
            first = tick() - start
            guards(ex, owner, state)
            total = tick() - start
            work = task(cdp) - before
        finally:
            writer.close()
        validate(writer, unique, PASSED)
    return dict(first=first, total=total, task=work)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=2000)
    engine.start()
    try:
        page = engine._require_page()
        controls(engine, page)
        cdp = engine._context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        with args.out.open("x", encoding="utf-8") as stream:
            for n in (1000, 50, 1) if args.reverse else (1, 50, 1000):
                for name in reversed(OWNERS) if args.reverse else OWNERS:
                    assert page.evaluate(PAGE, [n, 0]) == n
                    for arm in ARMS:
                        measure(engine, cdp, name, arm)
                    for i in range(18):
                        index = (0, n // 2, n - 1)[(i // 2) % 3]
                        assert page.evaluate(PAGE, [n, index]) == n
                        for arm in ARMS[::-1] if bool(i % 2) != args.reverse else ARMS:
                            result = measure(engine, cdp, name, arm)
                            result.update(
                                n=n, index=index, i=i, name=name, arm=arm, reverse=args.reverse
                            )
                            print(json.dumps(result), file=stream, flush=True)
                        assert page.evaluate(
                            "pos=>list.children[pos]===chosen && statusNode.innerText==='Ready'",
                            index,
                        )
                    print(n, name, "complete", flush=True)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
