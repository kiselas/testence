// Opt-in local Playwright 1.62.0 driver. Count callback entries, not DOM matches.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { createHash } from "node:crypto";

const output = process.env.S8375_REPORT;
const session = process.env.S8375_SESSION;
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
    const row = {
      id: id ? Number(id[1]) : null,
      strict: p.strict === true, visible: p.state === "visible", omit: p.omitReturnValue === true,
      budget: null, backoff: null, loops: 0, polls: 0, ok: null, late: 0
    };
    active.set(meta, {row, start: process.cpuUsage()});
    rows.push(row);
  },
  onAfterCall(_, meta) {
    const sample = active.get(meta);
    if (!sample) return;
    const {row, start} = sample;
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
  const retry = frame.retryWithProgressAndTimeouts;
  if (typeof retry !== "function") throw Error("Unexpected frame");
  frame.retryWithProgressAndTimeouts = function (progress, delays, action) {
    const row = active.get(progress.metadata)?.row;
    if (!row) return retry.call(this, progress, delays, action);
    row.loops++;
    row.budget = progress.timeout;
    row.backoff = [...delays];
    // Preserve this, callback arguments and promise identity. Do not await or reschedule.
    return retry.call(this, progress, delays, function (...args) {
      if (row.ok === null) row.polls++;
      else row.late++;
      return action.apply(this, args);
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
