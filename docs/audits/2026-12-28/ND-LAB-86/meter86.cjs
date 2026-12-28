// Diagnostic workers only. Keep clocks and counts, never request or response data.
const worker = process.env.PYTEST_XDIST_WORKER;
if (process.argv.includes("run-driver") && process.env.LAB86 && worker) {
  if (!/^gw[0-3]$/.test(worker)) throw Error("unexpected driver owner");
  const { performance } = require("node:perf_hooks");
  const parse = JSON.parse, stringify = JSON.stringify;
  const now = () => performance.now();
  const calls = new Map(), cdp = new Map(), requests = new Map();
  const bodies = [], posts = [];
  const key = (obj, id) => (obj.sessionId || "") + ":" + id;
  JSON.parse = function(...args) {
    const obj = parse.apply(this, args);
    if (Number.isInteger(obj?.id)) {
      if (obj.method === "body" && typeof obj.guid === "string") {
        const call = { start: now() };
        calls.set(obj.id, call);
        bodies.push(call);
      }
      const id = key(obj, obj.id);
      if (cdp.has(id)) {
        const row = cdp.get(id);
        row.cdpEnd = now();
        row.error = !!obj.error;
        cdp.delete(id);
      }
    } else if (obj?.method?.startsWith?.("Network.") && obj.params?.requestId) {
      const id = key(obj, obj.params.requestId);
      if (obj.method === "Network.requestWillBeSent" &&
          obj.params.type === "Fetch" && obj.params.request.method === "POST") {
        const row = { request: now() };
        requests.set(id, row);
        posts.push(row);
      }
      const row = requests.get(id);
      if (row && obj.method === "Network.responseReceived") {
        row.receive = now();
        row.receivedStamp = obj.params.timestamp;
      }
      if (row && obj.method === "Network.loadingFinished") {
        row.done = now();
        row.finishedStamp = obj.params.timestamp;
      }
    }
    return obj;
  };
  JSON.stringify = function(obj, ...args) {
    if (obj?.method === "Network.getResponseBody") {
      const row = requests.get(key(obj, obj.params.requestId));
      if (row) {
        row.cdpStart = now();
        cdp.set(key(obj, obj.id), row);
      }
    } else if (Number.isInteger(obj?.id) && !obj.method && !obj.sessionId && calls.has(obj.id)) {
      const call = calls.get(obj.id);
      call.end = now();
      call.error = !!obj.error;
      calls.delete(obj.id);
    }
    return stringify.call(this, obj, ...args);
  };
  process.on("exit", () => require("node:fs").writeFileSync(
    require("node:path").join(process.env.LAB86, worker + ".json"),
    stringify({bodies, posts}), {flag:"wx"}));
}
