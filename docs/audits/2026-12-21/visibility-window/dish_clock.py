"""Isolated observer for one text-only counter in the local NextDish menu.

No application text is returned. Only the four synthetic seeds are eligible.
A match is a layout observation, not proof of compositor or monitor delivery.
"""

import json
import time

from testence.engine import Target

FIELD = Target("css", '.view-options span[aria-live="polite"]')
SEEDS = ("4 из 4", "2 из 4", "6 из 6", "5 из 5")
WORLD = "nd058-dish-clock"
SCRIPT = r"""(() => {
    if (window !== top || !(ALLOWED)) return;
    const seeds = SEEDS;
    const history = [];
    let last = -1, raf = 0, overflow = false;
    function read() {
        const nodes = document.querySelectorAll('.view-options span[aria-live="polite"]');
        if (nodes.length !== 1) return -1;
        const el = nodes[0], child = el.firstChild;
        // The menu template is a single direct text node. Fail closed
        // for nested or split content, including a hidden fragment.
        if (!child || child.nodeType !== Node.TEXT_NODE || child.nextSibling) return -1;
        const code = seeds.indexOf(child.data.trim());
        if (code < 0) return -1;
        if (el.checkVisibility({opacityProperty:true,visibilityProperty:true})) {
            const range = document.createRange();
            range.selectNodeContents(child);
            for (const rect of range.getClientRects())
                if (rect.width > 0 && rect.height > 0) return code;
        }
        // A transition can complete without another DOM mutation.
        if (!raf) raf = requestAnimationFrame(() => { raf = 0; sample(); });
        return -1;
    }
    function sample() {
        const code = read();
        if (code === last) return;
        last = code;
        if (history.length >= 256) { overflow = true; return; }
        history.push([performance.now(), code]);
    }
    const observer = new MutationObserver(sample);
    observer.observe(document, {subtree:true, childList:true, characterData:true, attributes:true});
    sample();
    globalThis.dishRead = code => {
        const marks = [];
        let matched = false;
        for (const [at, value] of history) {
            if ((value === code) === matched) continue;
            matched = !matched;
            marks.push([at, matched]);
        }
        return {marks, overflow, now:performance.now()};
    };
    globalThis.dishStop = () => {
        observer.disconnect();
        if (raf) cancelAnimationFrame(raf);
        delete globalThis.dishRead;
    };
})()"""


def tick():
    return time.perf_counter_ns() / 1e6


class DishClock:
    source = SCRIPT
    seeds = SEEDS
    name = WORLD

    def __init__(self, page, *, synthetic=False):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.world = None
        self.cdp.send("Page.enable")
        self.frame = self.cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self.cdp.on("Runtime.executionContextCreated", self.created)
        self.cdp.send("Runtime.enable")
        allow = (
            'location.protocol === "data:"'
            if synthetic
            else 'location.origin === "http://127.0.0.1:15158"'
        )
        script = self.source.replace("ALLOWED", allow).replace("SEEDS", json.dumps(self.seeds))
        self.handle = self.cdp.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {"worldName": self.name, "source": script, "runImmediately": True},
        )["identifier"]

    def created(self, event):
        ctx = event["context"]
        if ctx["name"] == self.name and ctx["auxData"]["frameId"] == self.frame:
            self.world = ctx["uniqueId"]

    def close(self):
        try:
            if not self.page.is_closed():
                self.cdp.send(
                    "Page.removeScriptToEvaluateOnNewDocument", {"identifier": self.handle}
                )
                if self.world:
                    self.evaluate("globalThis.dishStop?.() ?? true")
        finally:
            self.cdp.detach()

    def evaluate(self, expression):
        assert self.world
        reply = self.cdp.send(
            "Runtime.evaluate",
            {"uniqueContextId": self.world, "expression": expression, "returnByValue": True},
        )
        assert not reply.get("exceptionDetails"), "observer unavailable"
        return reply["result"]["value"]

    def receipt(self, text, world, start, end):
        # No CDP trip during the measured wait. Take four post-call
        # brackets in the same document, allowing 1 ms clock rounding.
        assert world and world == self.world and start < end
        brackets = []
        for i in range(4):
            before = tick()
            if i == 0:
                data = self.evaluate(f"dishRead({self.seeds.index(text)})")
                assert not data["overflow"]
                now = data["now"]
            else:
                now = self.evaluate("performance.now()")
            brackets.append((before - now - 1, tick() - now + 1))
        lo = max(a for a, _ in brackets)
        hi = min(b for _, b in brackets)
        assert world == self.world and lo <= hi
        marks = [[at + (lo + hi) / 2 - start, matched] for at, matched in data["marks"]]
        result = dict(error=(hi - lo) / 2, marks=marks, elapsed=end - start)
        if "metrics" in data:
            result.update(metrics=data["metrics"], origin=(lo + hi) / 2 - start)
        return result


def split(clock):
    """Classify a single stable match. Never treat a lost observation as ready."""
    marks, error, elapsed = clock["marks"], clock["error"], clock["elapsed"]
    assert 0 < error <= 5 and elapsed > 0 and marks
    assert all(value is (i % 2 == 0) for i, (_, value) in enumerate(marks))
    assert all(a[0] <= b[0] for a, b in zip(marks, marks[1:]))
    at, matched = marks[-1]
    assert matched and at <= elapsed + error, "absent or late"
    assert len(marks) == 1 or marks[-2][0] < -error, "unstable during observation"
    phase = "ready" if at < -error else ("delayed" if at > error else "boundary")
    wait = min(elapsed, max(0, at))
    return phase, wait, elapsed - wait
