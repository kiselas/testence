"""Local menu instrumentation. No resource names, page values or request data in output."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from dish_clock import DishClock, tick
from menu_visibility import LINKS

from testence.dsl.steps import Actions


class HeadingClock(DishClock):
    def __init__(self, page, *, synthetic=False):
        extra = os.environ.get("ND_HEAD_THREAD", "1")
        assert extra in ("0", "1")
        self.source = self.source.replace("OBSERVE_TASKS", "true" if extra == "1" else "false")
        super().__init__(page, synthetic=synthetic)

    seeds = ("Аналитика", "Учебная кухня")
    name = "nd058-heading-clock"
    source = r"""(() => {
        if (window !== top || !(ALLOWED)) return;
        const seeds = SEEDS;
        const history = [[],[]];
        const layers = [{},{}];
        const tasks = [], turns = [{},{}];
        let longTasks;
        if (OBSERVE_TASKS && PerformanceObserver.supportedEntryTypes.includes('longtask')) {
            longTasks=new PerformanceObserver(list=>{
                for (const e of list.getEntries()) {
                    if (tasks.length>=128) overflow=true;
                    else tasks.push([e.startTime,e.startTime+e.duration]);
                }
            });
            longTasks.observe({type:'longtask',buffered:true});
        }
        let stopped = false, overflow = false, raf = 0;
        const stats={resources:0, scripts:0, bytes:0, lastScript:0};
        const resources = new PerformanceObserver(list => {
            for (const entry of list.getEntries()) {
                stats.resources++;
                stats.bytes += entry.transferSize;
                if (entry.initiatorType === 'script') {
                    stats.scripts++;
                    stats.lastScript = Math.max(stats.lastScript, entry.responseEnd);
                }
            }
        });
        resources.observe({type:'resource',buffered:true});
        function sample() {
            if (stopped) return;
            const matches=[[],[]];
            for (const h of document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role="heading"]')) {
                const code=seeds.indexOf(h.textContent.trim());
                if (code!==-1) matches[code].push(h);
            }
            for (const [i,nodes] of matches.entries()) {
                const titles=nodes.filter(h=>h.tagName==='H1');
                const h=titles[0];
                // Preserve the all-heading ambiguity signal. A collapsed
                // guest H3 is a different layer, never the page title.
                const collapsed=nodes.filter(n=>n.tagName==='H3'
                    && !n.getClientRects().length && !n.checkVisibility()).length;
                layers[i]={all:nodes.length,titles:titles.length,collapsed};
                const valid=titles.length===1 && (nodes.length===1 ||
                    (i===1 && nodes.length===2 && collapsed===1 &&
                     h.matches('header.restaurant-row h1.establishment-name')))
                    && !h.closest('[aria-hidden="true"], [inert]')
                    && !h.hasAttribute('aria-label') && !h.hasAttribute('aria-labelledby')
                    && (!h.hasAttribute('role') || h.getAttribute('role')==='heading')
                    && h.checkVisibility({opacityProperty:true,visibilityProperty:true})
                    && h.innerText.trim()===seeds[i]
                    && h.getBoundingClientRect().width>0 && h.getBoundingClientRect().height>0;
                const marks=history[i];
                if (valid !== (marks.at(-1)?.[1] ?? false)) {
                    if (marks.length>=64) overflow=true;
                    else marks.push([performance.now(),valid]);
                    if (OBSERVE_TASKS && valid) {
                        const at=marks.at(-1)[0];
                        const turn=turns[i]={timer:null,frame:null};
                        setTimeout(()=>{turn.timer=performance.now()-at;},0);
                        requestAnimationFrame(()=>{turn.frame=performance.now()-at;});
                    }
                }
                if (nodes.length===1 && !valid && !raf)
                    raf=requestAnimationFrame(()=>{ raf=0; sample(); });
            }
        }
        const observer = new MutationObserver(sample);
        observer.observe(document,{subtree:true, childList:true, characterData:true, attributes:true});
        sample();
        globalThis.dishRead=code=>{
            const nav=performance.getEntriesByType('navigation')[0];
            const metrics={...stats, ...layers[code], dcl:nav.domContentLoadedEventEnd,
                response:nav.responseEnd,
                dev:!!document.querySelector('script[src="/@vite/client"]'),
                built:!!document.querySelector('script[type="module"][src^="/assets/"]')};
            if (OBSERVE_TASKS) {
                const at=history[code].at(-1)?.[0];
                const overlap=tasks.filter(([a,b])=>a<=at && at<=b);
                metrics.thread={...turns[code],supported:!!longTasks,
                    long:tasks.length,overlap:overlap.length,
                    remaining:overlap.length ? overlap.at(-1)[1]-at : null};
            }
            return {now:performance.now(),overflow,marks:history[code],metrics};
        };
        globalThis.dishStop=()=>{
            stopped=true;
            resources.disconnect();
            longTasks?.disconnect();
            observer.disconnect();
            if (raf) cancelAnimationFrame(raf);
        };
    })()"""

    def read(self, page, target, world, start, end):
        assert (
            self.page is page
            and target.kind == "role"
            and target.value == "heading"
            and target.exact
        )
        return self.receipt(target.name, world, start, end)


@pytest.fixture(scope="session")
def heading_trace():
    mode = os.environ["ND_HEAD_MODE"]
    assert mode in ("dev", "built")
    with Path(os.environ["ND_HEAD_TRACE"]).open("x", encoding="utf-8") as stream:
        yield mode, stream


@pytest.fixture(autouse=True)
def observe_headings(testence_engine, heading_trace, request):
    engine = testence_engine
    assert engine.base_url.rstrip("/") == "http://127.0.0.1:15158"
    mode, stream = heading_trace
    main = engine._require_page()
    clocks = {main: HeadingClock(main)}
    pending = None
    samples = []
    goto = engine.goto
    check = engine.expect_visible
    visible = Actions.expect_visible
    click = Actions.click
    step = None

    def navigate(url):
        nonlocal pending
        page = engine._require_page()
        if page not in clocks:
            clocks[page] = HeadingClock(page)
        clock = clocks[page]
        old = clock.world
        start = tick()
        goto(url)
        pending = (page, start, tick(), old != clock.world, clock.world, False)

    def tapped(actions, target, *args, **kwargs):
        if kwargs.get("intent") not in LINKS:
            return click(actions, target, *args, **kwargs)
        page = engine._require_page()
        assert page is main
        clock = clocks[page]
        old = clock.world
        dispatch = engine.click

        def measured(*a, **kw):
            nonlocal pending
            start = tick()
            result = dispatch(*a, **kw)
            pending = (page, start, tick(), old != clock.world, clock.world, True)
            return result

        with patch.object(engine, "click", measured):
            return click(actions, target, *args, **kwargs)

    def label(actions, target, *args, **kwargs):
        nonlocal step
        step = f"s{actions._step_no + 1}"
        try:
            return visible(actions, target, *args, **kwargs)
        finally:
            step = None

    def timed(target, *args, **kwargs):
        nonlocal pending
        if target.kind != "role" or target.value != "heading":
            return check(target, *args, **kwargs)
        page, begin, prior_end, fresh, world, login = pending
        pending = None
        clock = clocks[page]
        start = tick()
        check(target, *args, **kwargs)
        end = tick()
        data = clock.read(engine._require_page(), target, world, start, end)
        data.update(
            step=step,
            secondary=page is not main,
            login=login,
            fresh=fresh,
            before=start - begin,
            prior=prior_end - begin,
        )
        samples.append(data)

    with (
        patch.object(engine, "goto", navigate),
        patch.object(Actions, "click", tapped),
        patch.object(Actions, "expect_visible", label),
        patch.object(engine, "expect_visible", timed),
    ):
        try:
            yield
        finally:
            for clock in clocks.values():
                if not clock.page.is_closed():
                    clock.close()
    print(
        json.dumps(dict(nodeid=request.node.nodeid, mode=mode, samples=samples)),
        file=stream,
        flush=True,
    )
