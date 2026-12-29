// Synthetic Playwright driver only. Observe JSON boundaries without logging payloads.
// Only one measured Python request is outstanding in this serial harness.
if (process.argv.includes("run-driver") && process.env.LAB_METER) {
  const { performance } = require("node:perf_hooks");
  const fs = require("node:fs");
  const parse = JSON.parse, stringify = JSON.stringify;
  const samples = [], pending = new Map();
  const clock = () => performance.now();
  const waiting = process.env.LAB_WAIT === "1";
  let active, start;
  JSON.parse = function (...args) {
    const obj = parse.apply(this, args);
    if (obj?.guid && (waiting ? obj.method === "waitForSelector" && obj.params?.omitReturnValue :
       obj.method === "getAttribute" && obj.params?.name === "data-scan")) {
      active = { id: obj.id, start: clock(), cdp: 0, calls: 0 };
      if (process.env.LAB_CONTROL && samples.length === 2)
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 60);
    } else if (active && obj?.sessionId && pending.delete(obj.id) && !pending.size) {
      active.cdp += clock() - start;
    }
    return obj;
  };
  JSON.stringify = function (obj, ...rest) {
    if (active && obj?.sessionId && obj.id && obj.method) {
      if (!pending.size) start = clock();
      pending.set(obj.id, obj.method);
      ++active.calls;
    } else if (active && obj?.id === active.id && !obj.sessionId && !obj.method &&
               ("result" in obj || "error" in obj)) {
      const ms = clock() - active.start;
      // A timed-out driver command may return before its CDP request.
      if (pending.size) active.cdp += active.start + ms - start;
      const sample = [active.id, ms, active.cdp, active.calls, pending.size];
      if (waiting) sample.push([...pending.values()]);
      samples.push(sample);
      active = undefined;
      pending.clear();
    }
    return stringify.call(this, obj, ...rest);
  };
  process.on("exit", () => fs.writeFileSync(process.env.LAB_METER, stringify(samples)));
}
