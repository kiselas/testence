// Opt-in local Playwright 1.62.0 driver. Count callback entries, not DOM matches.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import { AsyncLocalStorage } from "node:async_hooks";

const output = process.env.S8375_REPORT;
const session = process.env.S8375_SESSION;
const kind = process.env.S8375_KIND ?? "text";
if (!["text", "hidden"].includes(kind)) throw Error("Unexpected poll kind");
const hidden = kind === "hidden";
const lookups = hidden ? new AsyncLocalStorage() : null;
if (!/^[a-f0-9]{32}$/.test(session ?? "")) throw Error("Missing session");
if (!output || process.argv[2] !== "run-driver") throw Error("Unexpected driver");
const bundle = path.join(path.dirname(process.argv[1]), "lib", "coreBundle.js");
const hash = createHash("sha256").update(fs.readFileSync(bundle)).digest("hex");
if (hash !== "3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66")
  throw Error("Unsupported Playwright driver");
const { server } = createRequire(import.meta.url)(bundle);
const frames = new WeakSet();
const listeners = new WeakSet();
const active = new WeakMap();
const rows = [];
const listener = {
  onBeforeCall(_, meta) {
    if (meta.type !== "Frame" || meta.method !== "waitForSelector") return;
    const id = /^call@(\d+)$/.exec(meta.id);
    const p = meta.params;
    // The pinned Python binding only sends this flag for the text wait
    // under observation. Other frame waits must not inflate the totals.
    if (hidden ? p.state !== "hidden" : p.omitReturnValue !== true) return;
    const row = {
      id: id ? Number(id[1]) : null,
      strict: p.strict === true, visible: p.state === "visible", omit: p.omitReturnValue === true,
      budget: null, backoff: null, loops: 0, polls: 0, ok: null, late: 0,
      spans: [], elapsedNs: null, abortNs: null
    };
    if (hidden) {
      row.hidden = true;
      row.lookups = [];
    }
    active.set(meta, {row, start: process.cpuUsage(), origin: process.hrtime.bigint()});
    rows.push(row);
  },
  onAfterCall(_, meta) {
    const sample = active.get(meta);
    if (!sample) return;
    const {row, start, origin} = sample;
    row.elapsedNs = Number(process.hrtime.bigint() - origin);
    sample.detach?.();
    const cpu = process.cpuUsage(start);
    row.cpuUs = cpu.user + cpu.system;
    row.ok = !meta.error;
    active.delete(meta);
  }
};

function observe(frame) {
  if (frames.has(frame)) return;
  frames.add(frame);
  const instrumentation = frame.instrumentation;
  if (!listeners.has(instrumentation)) {
    listeners.add(instrumentation);
    instrumentation.addListener(listener, null, { order: "last" });
  }
  if (hidden) {
    const selectors = frame.selectors;
    const lookup = selectors.callOnSelectorHandle;
    if (typeof lookup !== "function") throw Error("Unsupported selector lookup");
    selectors.callOnSelectorHandle = function(selector, options, ...args) {
      const current = lookups.getStore();
      if (!current || current.frame !== frame)
        return lookup.call(this, selector, options, ...args);
      const {row, origin, index} = current;
      if (row.ok !== null || row.abortNs !== null || row.lookups[index] !== null) {
        row.late++;
        return lookup.call(this, selector, options, ...args);
      }
      const span = [Number(process.hrtime.bigint() - origin), null, null, options?.strict === true];
      row.lookups[index] = span;
      function finish(result) {
        if (span[1] !== null) return;
        span[1] = Number(process.hrtime.bigint() - origin);
        span[2] = result;
      }
      try {
        const promise = lookup.call(this, selector, options, ...args);
        promise.then(() => finish("done"), () => finish("error"));
        return promise;
      } catch (error) {
        finish("error");
        throw error;
      }
    };
  }
  const retry = frame.retryWithProgressAndTimeouts;
  if (typeof retry !== "function") throw Error("Unexpected frame");
  frame.retryWithProgressAndTimeouts = function (progress, delays, action) {
    const sample = active.get(progress.metadata);
    if (!sample) return retry.call(this, progress, delays, action);
    const {row, origin} = sample;
    row.loops++;
    row.budget = progress.timeout;
    row.backoff = [...delays];
    // ProgressController signals cancellation synchronously, before the
    // pending race rejects and onAfterCall observes dispatcher cleanup.
    const abort = () => {
      row.abortNs = Number(process.hrtime.bigint() - origin);
      const lookup = row.lookups?.at(-1);
      if (lookup && lookup[1] === null) {
        lookup[1] = row.abortNs;
        lookup[2] = "cut";
      }
      const last = row.spans.at(-1);
      if (last && last[1] === null) {
        last[1] = row.abortNs;
        last[2] = "cut";
      }
    };
    if (progress.signal.aborted) abort();
    else {
      progress.signal.addEventListener("abort", abort, {once: true});
      sample.detach = () => progress.signal.removeEventListener("abort", abort);
    }
    // Monitor settlement on a side branch. Return the original promise to
    // Playwright. No selector, node or rejection payload is retained.
    return retry.call(this, progress, delays, function (...args) {
      if (row.ok !== null || row.abortNs !== null) {
        row.late++;
        return action.apply(this, args);
      }
      row.polls++;
      const span = [Number(process.hrtime.bigint() - origin), null, null];
      row.spans.push(span);
      const again = args[1];
      function finish(kind) {
        if (span[1] !== null) return;
        span[1] = Number(process.hrtime.bigint() - origin);
        span[2] = kind;
      }
      try {
        if (hidden) row.lookups.push(null);
        const result = hidden
          ? lookups.run({frame, row, origin, index:row.polls-1}, () => action.apply(this,args))
          : action.apply(this, args);
        result.then(value => finish(value === again ? "retry" : "return"), () => finish("error"));
        return result;
      } catch (error) {
        finish("error");
        throw error;
      }
    });
  };
}

const proto = server.DispatcherConnection.prototype;
const register = proto.registerDispatcher;
proto.registerDispatcher = function (dispatcher) {
  const result = register.call(this, dispatcher);
  if (dispatcher._type === "Frame") observe(dispatcher._object);
  return result;
};
process.once("exit", code => {
  if (code === 0)
    fs.writeFileSync(output, JSON.stringify({session, rows}), {flag: "wx"});
});
