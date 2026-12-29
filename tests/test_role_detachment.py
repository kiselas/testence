"""Interrupt the browser-side observation after native selector resolution."""

from testence.dsl import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

SAVE = Target("role", "button", name="Save")


def test_isolated_role_capture_rejects_detachment_and_adoption(tmp_path, monkeypatch):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    script = """el => {
        if (el.id === 'replace') el.replaceWith(Object.assign(el.cloneNode(true),{id:'new'}));
        if (el.id === 'remove') el.remove();
        if (el.id === 'adopt') document.querySelector('iframe').contentDocument.body.append(el);
        return (ORIGINAL)(el);
    }""".replace("ORIGINAL", engine._CURRENT_FINGERPRINT)
    monkeypatch.setattr(engine, "_CURRENT_FINGERPRINT", script)
    store = FingerprintStore(tmp_path / "roles.json", worker="")
    try:
        engine.start()
        page = engine.native_page()
        with EvidenceWriter(tmp_path) as writer:
            actions = Actions(engine, writer, "case", store=store)
            page.set_content("<button id=known>Save</button>")
            actions.expect_visible(SAVE, "save")
            known = store.get("case", "save")
            assert known and known["id"] == "known"
            for change in ("remove", "replace", "adopt"):
                page.set_content(f"<button id={change}>Save</button><iframe></iframe>")
                actions.expect_visible(SAVE, "save")
                assert store.get("case", "save") == known
                if change == "replace":
                    assert engine.element_fingerprint(SAVE)["id"] == "new"
                else:
                    assert engine.element_fingerprint(SAVE) == {}
    finally:
        engine.stop()
