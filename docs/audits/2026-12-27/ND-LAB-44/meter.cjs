// Preloaded in the diagnostic Playwright driver only. Do not retain argument text.
if (process.argv.includes("run-driver") && process.env.LAB44_NODE) {
  const fs = require("node:fs");
  const { performance } = require("node:perf_hooks");
  const now = () => performance.now();
  const parse = JSON.parse, stringify = JSON.stringify;
  const calls = [], cdp = [], network = [], frames = [], active = new Map(), pending = new Map();
  const id = obj => (obj.sessionId || "") + ":" + obj.id;
  function classify(obj) {
    if (obj.method === "Input.dispatchMouseEvent")
      return obj.params.type;
    if (obj.method !== "Runtime.callFunctionOn")
      return "";
    const args = obj.params.arguments || [];
    const marks = ["checkElementStates", "setupHitTargetInterceptor", "querySelectorAll",
                   "checkHitTargetAt", "hitTargetInterceptor", "getBoundingClientRect",
                   "viewportSize", "interceptor.stop", "elementState"];
    for (const arg of args)
      if (typeof arg.value === "string")
        for (const mark of marks)
          if (arg.value.includes(mark))
            return mark;
    return "";
  }
  JSON.parse = function(...args) {
    const obj = parse.apply(this, args);
    if (obj?.method === "Runtime.consoleAPICalled" &&
        obj.params.args?.[0]?.value === "__LAB44_FRAMES__") {
      const probe = parse(obj.params.args[1].value);
      if (typeof probe.trusted !== "boolean" || typeof probe.visible !== "boolean" ||
          !Number.isFinite(probe.down) || !Number.isFinite(probe.click) ||
          !Array.isArray(probe.ticks) || !probe.ticks.every(Number.isFinite))
        throw Error("invalid frame receipt");
      frames.push([now(), probe.trusted, probe.visible, probe.down, probe.click, probe.ticks]);
    }
    if (Number.isInteger(obj?.id)) {
      if (typeof obj.guid === "string" && obj.method) {
        const row = [obj.id, obj.method, now(), null];
        calls.push(row);
        active.set(obj.id, row);
      } else if (!obj.method) {
        const key = id(obj), row = pending.get(key);
        if (row) {
          row[3] = now();
          row[5] = !!obj.error;
          pending.delete(key);
        }
      }
    } else if (obj?.method === "Network.requestWillBeSent" &&
               obj.params?.type === "Fetch" && obj.params.request.method === "POST") {
      network.push([now(), obj.params.timestamp]);
    } else if (obj?.method === "Network.responseReceived" && obj.params?.type === "Fetch") {
      const t = obj.params.response.timing;
      network.push([now(), obj.params.timestamp, t?.sendEnd, t?.receiveHeadersStart]);
    }
    return obj;
  };
  JSON.stringify = function(obj, ...args) {
    if (Number.isInteger(obj?.id)) {
      if (typeof obj.method === "string" && obj.method.includes(".")) {
        const row = [obj.id, obj.method, now(), null, classify(obj), null];
        cdp.push(row);
        pending.set(id(obj), row);
      } else if (!obj.method && !obj.sessionId && active.has(obj.id)) {
        active.get(obj.id)[3] = now();
        active.delete(obj.id);
      }
    }
    return stringify.call(this, obj, ...args);
  };
  process.on("exit", () => fs.writeFileSync(process.env.LAB44_NODE,
    stringify({calls, cdp, network, frames}), {flag:"wx"}));
}
