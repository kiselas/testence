"""One order block (12 by default). The test module and plan are identical in both groups."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB44 = HERE.parent / "ND-LAB-44"
sys.path.insert(0, str(HERE.parents[3] / "bench"))
import session_scale as fixture  # noqa: E402

BUTTONS = [f"#catalog > .dish{n} > button" for n in (12, 54, 93)]


def configure(capture, eager, *, catalog=None, reverse=False):
    plan = fixture.PLAN
    if reverse:
        plan["id"] = "session.scale.reverse"
    expected = "93,54,12" if reverse else "12,54,93"
    plan["scenarios"][0]["claims"].insert(0, "selection")
    plan["claims"].append(
        dict(id="selection", statement="Select the three items in order", oracles=["ui"])
    )
    plan["assertions"].append(
        dict(id="a.selection", claim_id="selection", oracle="ui", expected=expected)
    )
    actions = plan["x-testence-ui"]["a.visible"]["actions"]
    buttons = BUTTONS[::-1] if reverse else BUTTONS
    clicks = [dict(method="click", target=f"css={selector!r}") for selector in buttons]
    actions[1:1] = clicks
    plan["x-testence-ui"]["a.selection"] = dict(
        check="expect_text", target="testid='selection'", actions=actions[:-1]
    )
    fixture.TEST = (HERE / "case.py").read_text(encoding="utf-8")
    if reverse:
        assert fixture.TEST.count("(12, 54, 93)") == 1 and fixture.TEST.count('"12,54,93"') == 2
        fixture.TEST = fixture.TEST.replace("(12, 54, 93)", "(93, 54, 12)").replace(
            '"12,54,93"', '"93,54,12"'
        )
    page = catalog if catalog is not None else (HERE / "catalog.html").read_text(encoding="utf-8")
    page = page.replace("CAPTURE", "true " if capture else "false").replace(
        "EAGER", "true " if eager else "false"
    )
    send = fixture.TargetApp.send
    selections = {}

    def respond(self, status, data="", kind="application/json", cookie=None):
        # The fixture calls send while holding its per-server lock.
        if self.path == "/form" and status == 200:
            assert kind == "text/html"
            data = page
        elif self.path in ("/save", "/state") and status < 300:
            key = self.headers["Cookie"].removeprefix("session=")
            if self.path == "/save":
                assert status == 201 and key not in selections
                selections[key] = self.headers.get("X-Selection")
            elif self.command == "DELETE":
                selections.pop(key, None)
            elif key in selections:
                data = json.dumps(dict(json.loads(data), selection=selections[key]))
        return send(self, status, data, kind, cookie)

    fixture.TargetApp.send = respond
    return selections


def run(path, mode, *, catalog=None, channel=None, cases=12, reverse=False):
    assert mode in ("eager", "late", "plain-eager", "plain-late")
    capture = not mode.startswith("plain-")
    selections = configure(capture, mode.endswith("eager"), catalog=catalog, reverse=reverse)
    if capture:
        os.environ["LAB44_DIR"] = str(path)
        os.environ["LAB44_METER"] = (LAB44 / "meter.cjs").as_posix()
        source = (LAB44 / "probe.py").read_text(encoding="utf-8")
        check = """assert params["selector"] == 'internal:role=button[name="Save"s]' """
        assert source.count(check.rstrip()) == 1
        buttons = BUTTONS[::-1] if reverse else BUTTONS
        selectors = [*buttons, 'internal:role=button[name="Save"s]']
        # Only the three fixed CSS buttons and Save may be clicked, in order.
        probe = source.replace(
            check.rstrip(),
            f'assert params["selector"] == {selectors!r}[sum(c[1]=="click" for c in calls)%4]',
        )
        fixture.START_PROBE += "\n" + probe
    assert fixture.TEST.count("range(12)") == 1
    fixture.TEST = fixture.TEST.replace("range(12)", "range(CASES)")
    sys.argv = [sys.argv[0], "--out", str(path), "--cases", str(cases), "--offset-ms", "0"]
    if channel:
        sys.argv.extend(["--channel", channel])
        # Use the same channel assertion as session_scale with our formatted template.
        anchor = "    value = "
        assert fixture.TEST.count(anchor) == 1
        fixture.TEST = fixture.TEST.replace(
            anchor,
            '    assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]\n'
            + anchor,
        )
    fixture.main()
    assert not selections


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
