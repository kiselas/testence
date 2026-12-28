// Private pairedcss experiment, loaded by the pinned click observer only.
// The same Playwright retry loop owns the deadline, selector and pointer action.
import fs from "node:fs";
import { AsyncLocalStorage } from "node:async_hooks";
import path from "node:path";
import { pathToFileURL } from "node:url";

export function installSeek(output, active, now) {
  const mode = process.env.S8435_MODE;
  const scope = process.env.S8435_SCOPE;
  if (!["native", "denser"].includes(mode) || !["fixture", "dashboard"].includes(scope))
    throw Error("Unexpected seek experiment");
  const folder = path.dirname(output);
  const local = pathToFileURL(path.resolve(folder, "index.html")).href;
  const rows = [];
  const pages = new WeakSet();
  const frames = new WeakSet();
  const callback = new AsyncLocalStorage();
  const link = scope === "fixture" ? 'a[href="#banquets"]' : 'a[href="/banquets"]';

  function start(frame, meta, sample) {
    if (!sample.safe || !sample.id || frame !== frame._page.mainFrame()) return;
    const url = frame.url().split(/[?#]/, 1)[0];
    const fixture = scope === "fixture";
    if (url !== (fixture ? local : "http://127.0.0.1:15166/dashboard")) return;
    if (meta.params.selector !== link) return;
    const row = {id:sample.id, begin:sample.events[0][1], timeout:meta.timeout, loops:0, polls:[]};
    sample.usage = process.cpuUsage();
    rows.push(row);
    sample.seek = row;
  }

  function attach(frame) {
    if (frames.has(frame)) return;
    frames.add(frame);
    // Measure the existing strict lookup only. A second page read here would
    // change the next poll and could observe a different element.
    const selectors = frame.selectors;
    const lookup = selectors.callOnSelectorHandle;
    selectors.callOnSelectorHandle = function(selector, options, ...args) {
      const current = callback.getStore();
      if (!current || current.frame !== frame)
        return lookup.call(this, selector, options, ...args);
      const {poll} = current;
      const sample = {
        start: now(),
        exact: selector === link && options?.strict === true && options?.markTargets === "all",
      };
      poll.lookups.push(sample);
      const result = lookup.call(this, selector, options, ...args);
      function finish(kind) {
        sample.end = now();
        sample.kind = kind;
      }
      result.then(value => finish(value === null ? "empty" : value?.result ? "handle" : "unknown"),
        () => finish("error"));
      return result;
    };
    const page = frame._page;
    if (!pages.has(page)) {
      pages.add(page);
      const check = page.performActionPreChecks;
      page.performActionPreChecks = function(progress, ...args) {
        const row = active.get(progress.metadata)?.seek;
        const poll = row?.polls.at(-1);
        if (!poll || row.attempt !== undefined) return check.call(this, progress, ...args);
        poll.checks++;
        poll.pre = now();
        const result = check.call(this, progress, ...args);
        const finish = () => { poll.checked = now(); };
        result.then(finish, finish);
        return result;
      };
    }
    const retry = frame.retryWithProgressAndTimeouts;
    frame.retryWithProgressAndTimeouts = function(progress, delays, action) {
      const row = active.get(progress.metadata)?.seek;
      if (!row || ++row.loops !== 1) return retry.call(this, progress, delays, action);
      row.budget = progress.timeout;
      row.native = [...delays];
      // Insert one observation at 120 ms and four within the first
      // 500 ms gap. Do not truncate the deadline or change the final rate.
      const expected = [20,50,100,100,500].filter(d => d*5 <= progress.timeout);
      row.eligible = JSON.stringify(expected) === JSON.stringify(delays) && expected.length >= 4;
      const dense = [20,50,50,50,100];
      if (expected.length === 5) dense.push(100,100,100,100,100,500);
      row.used = mode === "denser" && row.eligible ? dense : [...delays];
      return retry.call(this, progress, row.used, function(...args) {
        const poll = {start:now(), checks:0, lookups:[]};
        row.polls.push(poll);
        const result = callback.run({frame, poll}, () => action.apply(this,args));
        function finish(kind) {
          poll.end = now();
          poll.kind = kind;
        }
        result.then(value => finish(value === args[1] ? "retry" : "return"), () => finish("error"));
        return result;
      });
    };
  }
  function finish(sample) {
    if (!sample.seek) return;
    const cpu = process.cpuUsage(sample.usage);
    sample.seek.cpuUs = cpu.user + cpu.system;
    delete sample.usage;
    sample.seek.end = sample.events.at(-1)[1];
    sample.seek.ok = sample.events.at(-1)[0] === "end";
    delete sample.seek;
  }
  function save() {
    fs.writeFileSync(path.join(folder, "seek.json"),
      JSON.stringify({mode,scope,run:path.basename(folder),rows}), {flag:"wx"});
  }
  return {start, attach, finish, save};
}
