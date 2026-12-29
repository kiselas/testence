"""Sample scheduling slices around local synthetic saves. Never persist raw trace packets."""

import json
import re
import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-30"))
import shift  # noqa: E402

MARK = "nd31_anchor"
EXTRA = b"""<script>
window.anchor=performance.mark("nd31_anchor").startTime;
window.changed=[];
new MutationObserver(records=>changed.push(performance.now()))
    .observe(document.querySelector("#result"),{childList:true,subtree:true,characterData:true});
</script>"""


def unit(event):
    # Keep only a Chromium compilation unit name, never a path or a URL.
    value = event.get("args", {}).get("src_file", "")
    name = value.replace("\\", "/").rsplit("/", 1)[-1]
    return name if re.fullmatch(r"[a-zA-Z0-9_]{1,120}\.(cc|cpp|h)", name) else ""


def safe(name):
    if re.fullmatch(r"[a-zA-Z0-9_:. <>()~,-]{1,160}", name) and not re.search(
        "0x[0-9A-Fa-f]+", name
    ):
        return name
    return "other"


class Trace:
    def __init__(self, page):
        self.page = page
        self.session = page.context.new_cdp_session(page)
        self.session.on("Tracing.dataCollected", self.capture)
        self.session.on("Tracing.tracingComplete", self.finish)
        self.active = False

    def start(self):
        assert not self.active
        self.active = True
        self.markers = []
        self.events = []
        self.count = 0
        self.complete = None
        self.session.send(
            "Tracing.start",
            {
                "categories": "-*,toplevel,blink.user_timing,devtools.timeline,renderer.scheduler,v8",
                "transferMode": "ReportEvents",
            },
        )

    def capture(self, packet):
        for event in packet["value"]:
            self.count += 1
            if event["name"] == MARK:
                self.markers.append([event["pid"], event["tid"], event["ts"]])
            if event.get("ph") != "X" or event.get("dur", 0) < 5000:
                continue
            self.events.append(
                [
                    event["pid"],
                    event["tid"],
                    event["ts"],
                    event["dur"],
                    event.get("tdur"),
                    safe(event["name"]),
                    safe(event.get("args", {}).get("src_func", "")),
                    unit(event),
                ]
            )

    def finish(self, packet):
        self.complete = packet

    def stop(self):
        assert self.active
        self.session.send("Tracing.end")
        end = time.monotonic() + 30
        while self.complete is None:
            if time.monotonic() > end:
                raise TimeoutError("trace flush")
            self.page.wait_for_timeout(20)
        self.active = False
        assert not self.complete.get("dataLossOccurred")
        markers = sorted(self.markers, key=lambda m: m[2])
        keys = {tuple(m[:2]) for m in markers}
        return dict(
            count=self.count,
            markers=markers,
            events=sorted(e for e in self.events if tuple(e[:2]) in keys),
        )


def probe():
    engine = shift.cycle.form.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        page = engine.native_page()
        trace = Trace(page)
        trace.start()
        page.set_content("""<p id='result'></p>""" + EXTRA.decode())
        page.evaluate("()=>{const t=performance.now()+90;while(performance.now()<t){}}")
        data = trace.stop()
        print(data["count"], data["markers"], data["events"][:20])
        assert len(data["markers"]) == 1 and max(e[3] for e in data["events"]) >= 85000
    finally:
        engine.stop()


def measure(root, label, size, treatments, enabled):
    beats = shift.beats
    run = shift.cycle.run
    batches = []
    trace = None
    seen = 0

    def measured(context, *args):
        nonlocal trace, seen
        if enabled and seen % 4 == 0:
            if trace is None:
                trace = Trace(context[0].native_page())
            trace.start()
        check = context[0].expect_text
        returned = []

        def observe(target, *a, **kw):
            result = check(target, *a, **kw)
            if target.value == "#result":
                returned.append(shift.clock())
            return result

        with patch.object(context[0], "expect_text", observe):
            row = run(context, *args)
        assert len(returned) == (0 if row["fault"] == "wrong-ui" else 1)
        row["returned"] = returned
        seen += 1
        if enabled and seen % 4 == 0:
            data = trace.stop()
            assert len(data["markers"]) == 4
            batches.append(data)
            print("batch", seen, data["count"], len(data["events"]), flush=True)
            if seen == 48:
                trace.session.detach()
        return row

    with (
        patch.object(shift.cycle, "run", measured),
        patch.object(beats, "MONITOR", beats.MONITOR + EXTRA),
        patch.object(
            beats,
            "OBSERVE",
            beats.OBSERVE.replace("times:{", "times:{anchor:anchor,changed:changed,"),
        ),
    ):
        shift.measure(root, label, size, 30, treatments)
    assert seen == 48
    with (root / label / "slices.json").open("x", encoding="utf-8") as file:
        json.dump(batches, file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:] == ["probe"]:
        probe()
    else:
        assert sys.argv[4] in ("trace", "plain")
        measure(
            Path(sys.argv[1]).resolve(),
            sys.argv[2],
            int(sys.argv[3]),
            sys.argv[5:],
            sys.argv[4] == "trace",
        )
