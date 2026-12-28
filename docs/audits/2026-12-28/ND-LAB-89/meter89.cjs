// Diagnostic driver processes only. No selectors, arguments or page data are saved.
const worker = process.env.PYTEST_XDIST_WORKER;
if (process.argv.includes("run-driver") && process.env.LAB89_DIR && worker) {
  if (!/^gw[0-3]$/.test(worker)) throw Error("unexpected driver");
  const { performance } = require("node:perf_hooks");
  const now = () => performance.now();
  const parse = JSON.parse, stringify = JSON.stringify, timer = global.setTimeout;
  const calls = [], cdp = new Map();
  let active = null;
  let cpu;
  const key = msg => (msg.sessionId || "") + ":" + msg.id;

  JSON.parse = function(...args) {
    const obj = parse.apply(this, args);
    if (!Number.isInteger(obj?.id)) return obj;
    if (obj.method === "waitForSelector" && typeof obj.guid === "string" &&
        obj.params?.state === "hidden") {
      if (active) throw Error("overlapping hidden commands");
      active = { id: obj.id, start: now(), timeout: obj.metadata.timeout, strict: obj.params.strict, timers: [], calls: [] };
      calls.push(active);
      cpu = process.cpuUsage();
    } else if (cdp.has(key(obj))) {
      const row = cdp.get(key(obj));
      row.end = now();
      row.error = !!obj.error;
      cdp.delete(key(obj));
    }
    return obj;
  };
  JSON.stringify = function(obj, ...args) {
    if (active && Number.isInteger(obj?.id)) {
      if (obj.sessionId && typeof obj.method === "string") {
        const row = { method: obj.method, begin: now() };
        cdp.set(key(obj), row);
        active.calls.push(row);
      } else if (active.id === obj.id && !obj.method && !obj.sessionId) {
        active.end = now();
        active.error = !!obj.error;
        const used = process.cpuUsage(cpu);
        active.cpu = (used.user + used.system) / 1000;
        active = null;
      }
    }
    return stringify.call(this, obj, ...args);
  };
  global.setTimeout = function(callback, ms, ...args) {
    if (!active || ![20,50,100,500].includes(ms)) return timer.apply(this, arguments);
    if (ms > active.timeout / 5 || !new Error().stack.includes("retryWithProgressAndTimeouts"))
      return timer.apply(this, arguments);
    const span = { begin: now(), requested: ms };
    active.timers.push(span);
    return timer.call(this, function(...values) {
      span.end = now();
      return callback.apply(this, values);
    }, ms, ...args);
  };
  process.on("exit", () => require("node:fs").writeFileSync(
    require("node:path").join(process.env.LAB89_DIR, worker + ".json"),
    stringify(calls), {flag: "wx"}));
}
