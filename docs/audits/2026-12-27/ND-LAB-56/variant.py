"""Only vary the isolated CSS fingerprint. Reuse the production selector engine."""

import json

from testence.engine import outcome_snapshot as snapshot

ORIGINAL = snapshot.fingerprint
MODES = ("scan", "capture")


def read(scope, locator, mode):
    if mode == "scan":
        scan = (
            scope.locator("testence_scan=start")
            .or_(locator.first.locator("testence_scan=fingerprint"))
            .or_(scope.locator("testence_scan=end"))
        )
    else:
        assert mode == "capture"
        scan = (
            locator.first.locator("testence_scan=capture")
            .or_(scope.locator("testence_scan=missing"))
            .first
        )
    raw = scan.get_attribute("data-scan", timeout=500)
    return json.loads(raw) if raw else None


def instrument(mode, receipts):
    assert mode in MODES

    def diagnostic(scope, locator, css=None):
        if not css or snapshot.row_parts(css):
            return ORIGINAL(scope, locator, css)
        result = read(scope, locator, mode)
        receipts.append((css, result))
        return result

    return diagnostic
