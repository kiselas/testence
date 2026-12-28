"""S8-324. Separate a strict text receipt from the optional diagnostic in S8-321."""

import json
import sys
from pathlib import Path

from read_cost import SELECTOR_TEMPLATE, Checks, Engine
from read_cost_bench import OK, PAGE, STATUS, check, run

from testence.assurance import ui_steps
from testence.engine._fingerprint import FingerprintFailure
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore


def after_match(capture):
    # 'ok' is produced only by the receipt branch after native visibility
    # and uniqueness. Only the diagnostic can fail inside this try block.
    encode = """(() => {
        try {
            const fp = (__CAPTURE__)(first);
            return 'ok:' + JSON.stringify(fp);
        } catch {
            return 'ok:error';
        }
    })()""".replace("__CAPTURE__", capture)
    return SELECTOR_TEMPLATE.replace("__CANDIDATE__", "root").replace("__RECEIPT__", encode)


class Deferred(Engine):
    selector = after_match(Engine._CURRENT_FINGERPRINT)

    def decode(self, raw):
        if not isinstance(raw, str) or not raw.startswith("ok:"):
            raise RuntimeError("Missing text confirmation")
        if raw == "ok:error":
            return FingerprintFailure()
        try:
            value = json.loads(raw[3:])
        except (ValueError, RecursionError):
            return FingerprintFailure(invalid=True)
        if value is None:
            return {}
        if not self._valid_fingerprint(value):
            return FingerprintFailure(invalid=True)
        return value


# Fail only the diagnostic. No hooks into matching or the Playwright transport.
SYNTHETIC = """el => {
    switch (el.id) {
        case 'exception': throw Error('private-fixture');
        case 'scalar': return 'private-fixture';
        case 'shape': return {text: 'private-fixture'};
        case 'missing': return null;
        case 'serialization': return 17n;
        case 'undefined': return undefined;
        default: return (__REAL__)(el);
    }
}""".replace("__REAL__", Engine._CURRENT_FINGERPRINT)


class Faults(Deferred):
    selector = after_match(SYNTHETIC)


FAULTS = dict(
    exception="error",
    scalar="invalid",
    shape="invalid",
    missing="empty",
    serialization="error",
    undefined="invalid",
)


def controls(root):
    root.mkdir()
    engine = Faults(headed=False, debug_port=0, timeout_ms=1000, browser_channel="chromium")
    engine.combined = True
    for bad in (None, "", "error", "private-fixture", '{"id":"fake"}'):
        try:
            engine.decode(bad)
        except RuntimeError as exc:
            assert str(exc) == "Missing text confirmation"
        else:
            raise AssertionError("Missing confirmation was accepted")
    store = FingerprintStore(root / "memory.json", worker="")
    try:
        engine.start()
        page = engine._require_page()
        page.set_content(PAGE + OK)
        original = engine._locate(STATUS).evaluate_all(engine._FIRST_FINGERPRINT)
        assert original["id"] == "ok"
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
            for name in FAULTS:
                store.record(name, "Status", STATUS.describe(), original)
                page.set_content(PAGE + OK.replace('id="ok"', f'id="{name}"'))
                _, calls = check(Checks(engine, writer, name, store))
                assert calls == ["getAttribute"]
                assert store.get(name, "Status") == original
            broken = OK.replace('id="ok"', 'id="exception"')
            for name, body, outcome in (
                ("mismatch", broken.replace("Ready", "Other"), "failed"),
                ("duplicate", broken + OK, "inconclusive"),
                ("recovery", OK, "passed"),
            ):
                page.set_content(PAGE + body)
                check(Checks(engine, writer, name, store), outcome=outcome)
        store.flush()
        saved = FingerprintStore(root / "memory.json", worker="")
        ledger = (root / "steps/run.jsonl").read_bytes()
        assert b"private-fixture" not in ledger
        assert b"private-fixture" not in (root / "memory.json").read_bytes()
        events = [json.loads(line) for line in ledger.splitlines()]
        for name in (*FAULTS, "mismatch", "duplicate", "recovery"):
            group = [e for e in events if e["test"] == name]
            (assertion,) = [e for e in group if e["kind"] == "assertion"]
            (step,) = [e for e in group if e["kind"] == "step.end"]
            assert assertion["claim_id"] == "check" and assertion["assertion_id"] == "status"
            expected = {"mismatch": "failed", "duplicate": "inconclusive"}.get(name, "passed")
            assert assertion["outcome"] == expected
            assert step["status"] == ("ok" if expected == "passed" else "fail")
            assert step.get("fingerprint_status") == FAULTS.get(name)
            if expected == "passed":
                assert list(ui_steps(group)) == ["status"]
                assert saved.get(name, "Status") == original
            if name == "recovery":
                assert step["fingerprint"] == original
            else:
                assert not step.get("fingerprint")
            print(name, expected, step.get("fingerprint_status"))
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    output, source = map(Path, sys.argv[1:])
    output.mkdir()
    controls(output / "controls")
    run(output / "bench", source, Deferred)
