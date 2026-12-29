// Only for the local Playwright driver. Keep IDs, method names and times, never bodies.
if (process.argv.includes("run-driver") && process.env.LAB25_TRACE) {
  const { performance } = require("node:perf_hooks");
  const fs = require("node:fs");
  const parse = JSON.parse, stringify = JSON.stringify;
  const stamp = () => performance.now();
  const calls = [], cdp = [];
  const commands = new Map(), pending = new Map();
  let inject = process.env.LAB25_CONTROL === "1";
  const beats = [];
  if (process.env.LAB25_BEATS === "1")
    setInterval(() => beats.push(stamp()), 10).unref();
  let injected = null;
  const fetches = [], requests = new Map();
  const key = obj => (obj.sessionId || "") + ":" + obj.id;
  function begin(list, map, id, obj) {
    const row = [obj.id, obj.method, stamp(), null];
    list.push(row);
    map.set(id, row);
  }
  function finish(map, id) {
    const row = map.get(id);
    if (row) {
      row[3] = stamp();
      map.delete(id);
    }
  }
  JSON.parse = function (...args) {
    const obj = parse.apply(this, args);
    if (process.env.LAB25_WIRE === "1" && obj?.params?.type === "Fetch") {
      const p = obj.params;
      if (obj.method === "Network.requestWillBeSent" && p.request.method === "POST") {
        const row = [stamp()];
        requests.set(p.requestId, row);
        fetches.push(row);
      } else if (obj.method === "Network.responseReceived" && requests.has(p.requestId)) {
        const t = p.response.timing;
        requests.get(p.requestId).push(stamp(), t?.sendStart, t?.sendEnd, t?.receiveHeadersStart);
        requests.delete(p.requestId);
      }
    }
    if (Number.isInteger(obj?.id)) {
      if (typeof obj.guid === "string" && obj.method) {
        begin(calls, commands, obj.id, obj);
        if (inject && obj.method === "fill") {
          inject = false;
          injected = obj.id;
          Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 70);
        }
      } else if (!obj.method) {
        finish(pending, key(obj));
      }
    }
    return obj;
  };
  JSON.stringify = function (obj, ...rest) {
    if (Number.isInteger(obj?.id)) {
      if (typeof obj.method === "string" && obj.method.includes(".")) {
        begin(cdp, pending, key(obj), obj);
      } else if (!obj.method && !obj.sessionId) {
        finish(commands, obj.id);
      }
    }
    return stringify.call(this, obj, ...rest);
  };
  process.on("exit", () => fs.writeFileSync(process.env.LAB25_TRACE,
    stringify({calls, cdp, injected, fetches, beats}), {flag: "wx"}));
}
