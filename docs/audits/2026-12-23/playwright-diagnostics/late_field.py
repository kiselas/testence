"""Paired NextDish link timing on a disposable RU stand, outside the replay suite."""

import argparse
import json
import math
import os
import sys
import time
from collections import defaultdict
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from unittest.mock import patch

from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.api import ApiClient
from testence.assurance import ui_steps
from testence.dsl.steps import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

PRIMARY = "http://127.0.0.1:15166"
PREVIEW = "http://127.0.0.1:15167"
LINK = Target("css", 'a[href="/banquets"]')
CREATE = Target("role", "button", name="Новый шаблон", exact=True)
PROBE = """
if (location.origin === 'http://127.0.0.1:15166' && location.pathname === '/dashboard') {
  const selector = 'a[href="/banquets"]';
  const timing = window.__s8291 = {mount:null, count:0, trusted:0, event:null};
  const observer = new MutationObserver(() => {
    if (document.querySelector(selector)) {
      timing.mount = performance.now();
      observer.disconnect();
    }
  });
  observer.observe(document, {childList:true, subtree:true, attributes:true, attributeFilter:['href']});
  document.addEventListener('click', e => {
    if (e.target.closest(selector)) {
      timing.count++;
      timing.trusted += Number(e.isTrusted);
      timing.event = performance.now();
    }
  }, true);
}
"""


def sample(engine, writer, page, pair, side, kind):
    case = f"{pair}-{side}-{kind}"
    ex = Actions(engine, writer, case)
    budget = engine.timeout_ms
    original = Locator.click
    calls = []
    frames = os.environ.get("S8311_RAF") == "1"
    if frames:
        from frame_link import wait_link

    def click(locator, **options):
        assert not options.get("force") and "timeout" not in options and not calls
        left = budget
        if side % 2:
            deadline = time.monotonic() + budget / 1000
            try:
                limit = min(2450, budget // 2)
                if frames:
                    wait_link(locator, LINK.value, limit)
                else:
                    locator.wait_for(state="attached", timeout=limit)
            except PlaywrightTimeout:
                pass
            left = math.floor((deadline - time.monotonic()) * 1000)
            if left <= 0:
                raise PlaywrightTimeout("no time for click")
        calls.append(left)
        if side % 2:
            options["timeout"] = left
        return original(locator, **options)

    start = time.perf_counter()
    ex.goto(engine.base_url + "/dashboard")
    with patch.object(Locator, "click", click):
        begin = time.perf_counter()
        ex.click(LINK)
        hit = time.perf_counter()
    ex.expect_visible(CREATE, claim_id="menu", assertion_id="visible")
    ex.expect_enabled(CREATE, claim_id="menu", assertion_id="enabled")
    end = time.perf_counter()
    assert page.url == engine.base_url + "/banquets"
    data = page.evaluate("""() => ({...window.__s8291,
      dev: !!document.querySelector('script[src="/@vite/client"]'),
      built: !!document.querySelector('script[type="module"][src^="/assets/"]'),
      scripts: performance.getEntriesByType('resource').filter(r => r.initiatorType==='script').length,
      ready: performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd})""")
    assert data["dev"] is (side < 2) and data["built"] is (side >= 2)
    assert len(calls) == data["count"] == data["trusted"] == 1
    assert 0 < calls[0] <= budget
    assert data["ready"] > 0 and data["event"] >= data["mount"] > 0
    return dict(
        case=case,
        pair=pair,
        side=side,
        kind=kind,
        remaining=calls[0],
        load=(begin - start) * 1000,
        click=(hit - begin) * 1000,
        result=(end - hit) * 1000,
        total=(end - begin) * 1000,
        cycle=(end - start) * 1000,
        event=data["event"],
        mount=data["mount"],
        afterdom=data["mount"] - data["ready"],
        lag=data["event"] - data["mount"],
        trusted=data["trusted"],
        scripts=data["scripts"],
        built=data["built"],
        **({"read": "frame" if side % 2 else "none"} if frames else {}),
    )


def validate(path, rows):
    groups = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        groups[event["test"]].append(event)
    assert len(groups) == len(rows)
    for row in rows:
        events = groups[row["case"]]
        steps = [e for e in events if e["kind"] == "step.end"]
        starts = [e for e in events if e["kind"] == "step.start"]
        origin = PREVIEW if row["side"] >= 2 else PRIMARY
        assert starts[0]["intent"] == f"open {origin}/dashboard"
        assert [e["step"] for e in starts] == [e["step"] for e in steps]
        assert [e["operation"]["method"] for e in steps[1:]] == [
            "click",
            "expect_visible",
            "expect_enabled",
        ]
        assert all(e["status"] == "ok" for e in steps)
        assert set(ui_steps(events)) == {"visible", "enabled"}
        checks = [e for e in events if e["kind"] == "assertion"]
        assert [e["assertion_id"] for e in checks] == ["visible", "enabled"]
        assert all(e["outcome"] == "passed" and e["claim_id"] == "menu" for e in checks)


def series(root, actor, pairs, reverse, compare):
    from owner import login_response

    login = PlaywrightCdpEngine(PRIMARY, headed=False, debug_port=0)
    rows = []
    with ApiClient(PRIMARY) as api:
        try:
            login.start()
            page = login._require_page()
            page.goto(PRIMARY + "/login")
            page.get_by_placeholder("admin@example.com").fill(actor.email)
            page.locator('.login-form [type="password"]').fill(os.environ["ND058_DEMO_PASSWORD"])
            with login_response(page):
                page.get_by_role("button", name="Войти", exact=True).click()
            page.get_by_role("heading", name="Аналитика", exact=True).wait_for(state="visible")
            cookies = [c for c in page.context.cookies() if c["name"] == "service_auth"]
            assert len(cookies) == 1
            api.auth.cookies[:] = cookies
            login.stop()
            login = None
            print("phase login")
            with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
                for pair in range(pairs):
                    first = pair % 2 ^ int(reverse)
                    order = (first, 1 - first)
                    if compare:
                        order = tuple((pair + n) % 4 for n in (0, 1, 3, 2))
                        if reverse:
                            order = order[::-1]
                    for side in order:
                        origin = PREVIEW if side >= 2 else PRIMARY
                        engine = PlaywrightCdpEngine(origin, headed=False, debug_port=0)
                        try:
                            engine.start()
                            target = engine._require_page()
                            target.context.add_cookies(cookies)
                            target.add_init_script(PROBE.replace(PRIMARY, origin))
                            network = os.environ.get("S8312_READS") == "1"
                            if network:
                                from menu_reads import measure

                                target.add_init_script(
                                    "performance.setResourceTimingBufferSize(2000)"
                                )
                            for kind in ("fresh", "repeat"):
                                if network:
                                    from functools import partial

                                    action = partial(
                                        sample, engine, writer, target, pair, side, kind
                                    )
                                    rows.append(measure(target, origin, action))
                                else:
                                    rows.append(sample(engine, writer, target, pair, side, kind))
                        finally:
                            engine.stop()
                    print("phase pair", pair)
        finally:
            if login is not None:
                login.stop()
            if api.auth.cookies:
                api.post("/api/auth/logout").raise_for_status()
    (root / "samples.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    validate(root / "steps/run.jsonl", rows)
    return rows


def report(rows):
    for kind in ("fresh", "repeat"):
        arms = [[r for r in rows if r["side"] == s and r["kind"] == kind] for s in (0, 1)]
        assert [r["pair"] for r in arms[0]] == [r["pair"] for r in arms[1]]
        for k in ("load", "afterdom", "lag", "click", "result", "total", "cycle"):
            a, b = [[r[k] for r in arm] for arm in arms]
            diff = [y - x for x, y in zip(a, b, strict=True)]
            print(
                kind,
                k,
                *[round(x, 1) for x in (median(a), median(b), median(diff), sum(a), sum(b))],
                sum(d < 0 for d in diff),
            )


def run(root, pairs, reverse, dist):
    if not __debug__ or Path.cwd() != Path(os.environ["ND058_APP_ROOT"]) / "tests_e2e" / "testence":
        raise RuntimeError("Run from the isolated stand with assertions enabled")
    sys.path.append(str(Path.cwd()))
    from stand import banquet_session as stand
    from stand.service_environment import require_local_services

    require_local_services()
    assert stand.PRIMARY == PRIMARY
    root.mkdir(exist_ok=False)
    print("phase stand")
    preview = nullcontext()
    if dist:
        from late_preview import serve

        preview = serve(dist, root.parent)
    with stand.processes(), preview, stand.manager() as actor:
        before = actor.read()
        assert all(before[key] == [] for key in ("templates", "docs", "items"))
        rows = series(root, actor, pairs, reverse, bool(dist))
        assert actor.read() == before
    assert len(rows) == pairs * (8 if dist else 4)
    print("verified", len(rows))
    if not dist:
        report(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=6)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--dist", type=Path)
    args = parser.parse_args()
    assert args.pairs >= 1
    run(args.out.resolve(), args.pairs, args.reverse, args.dist)
