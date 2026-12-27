// Opt-in local measurements for Playwright Python 1.62.0. No wire or page data.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { createHash } from "node:crypto";

const output = process.env.S8310_REPORT;
if (!output || process.argv[2] !== "run-driver") throw Error("Unexpected driver");
const bundle = path.join(path.dirname(process.argv[1]), "lib", "coreBundle.js");
const hash = createHash("sha256").update(fs.readFileSync(bundle)).digest("hex");
if (hash !== "3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66")
  throw Error("Unsupported Playwright driver");
const { server } = createRequire(import.meta.url)(bundle);
const labels = new Map([
  ["attempting click action", "attempt"],
  ["retrying click action", "retry"],
  ["  waiting for element to be visible, enabled and stable", "check"],
  ["  element is visible, enabled and stable", "ready"],
  ["  element is not enabled", "disabled"],
  ["  element is not visible", "hidden"],
  ["  element is not stable", "moving"],
  ["  element is outside of the viewport", "outside"],
  ["  performing click action", "input"],
  ["  click action done", "done"],
  ["  navigations have finished", "settled"],
  ["  forcing action", "forced"],
]);
const t0 = process.hrtime.bigint();
const now = () => Number(process.hrtime.bigint() - t0);
const samples = [];
const active = new WeakMap();
const seek = process.env.S8435_MODE
  ? (await import("./seek_watch.mjs")).installSeek(output, active, now) : null;
const seen = new WeakSet();
const listener = {
  onBeforeCall(frame, meta) {
    if (meta.type !== "Frame" || meta.method !== "click") return;
    const id = /^call@(\d+)$/.exec(meta.id);
    const p = meta.params;
    const safe = p.strict === true && !p.trial && !p.force && !p.noWaitAfter;
    const sample = {id: id ? Number(id[1]) : null, safe, events: [["begin", now()]]};
    samples.push(sample);
    active.set(meta, sample);
    seek?.start(frame, meta, sample);
  },
  onCallLog(_, meta, name, message) {
    const sample = active.get(meta);
    if (!sample || name !== "api") return;
    const key = labels.get(message) ??
      (message.startsWith("  ") && message.endsWith(" intercepts pointer events") ? "covered" : null);
    if (key) sample.events.push([key, now()]);
    if (key === "attempt" && sample.seek) sample.seek.attempt ??= sample.events.at(-1)[1];
  },
  onAfterCall(_, meta) {
    const sample = active.get(meta);
    if (!sample) return;
    sample.events.push([meta.error ? "error" : "end", now()]);
    seek?.finish(sample);
    active.delete(meta);
  }
};
const proto = server.DispatcherConnection.prototype;
const register = proto.registerDispatcher;
proto.registerDispatcher = function (dispatcher) {
  const result = register.call(this, dispatcher);
  if (dispatcher._type === "Frame") {
    seek?.attach(dispatcher._object);
    const instrumentation = dispatcher._object.instrumentation;
    if (!seen.has(instrumentation)) {
      seen.add(instrumentation);
      instrumentation.addListener(listener, null, { order: "last" });
    }
  }
  return result;
};
process.once("exit", code => {
  if (code === 0) {
    fs.writeFileSync(output, JSON.stringify(samples), {flag: "wx"});
    seek?.save();
  }
});
