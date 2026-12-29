// Local synthetic document and fetch metadata. Do not retain URL, headers or body.
if (process.argv.includes("run-driver") && process.env.LAB36_NET) {
  const fs = require("node:fs");
  const { performance } = require("node:perf_hooks");
  const parse = JSON.parse;
  const rows = [], pending = new Map();
  JSON.parse = function (...args) {
    const obj = parse.apply(this, args);
    if (!["Document", "Fetch"].includes(obj?.params?.type)) return obj;
    const p = obj.params;
    if (obj.method === "Network.requestWillBeSent") {
      const match = /^http:\/\/127\.0\.0\.1:\d+\/edit\/((?:ok|wrong-ui|neighbor)-[01]--?\d+-[01])$/.exec(p.request.url);
      if (match) {
        const row = {
          name: match[1], kind: p.type, verb: p.request.method,
          start: p.timestamp * 1000, observed: performance.now()
        };
        rows.push(row);
        pending.set(p.requestId, row);
      }
    } else if (obj.method === "Network.responseReceived" && pending.has(p.requestId)) {
      const r = p.response, t = r.timing;
      Object.assign(pending.get(p.requestId), {
        end: p.timestamp * 1000, reported: performance.now(),
        status: r.status, protocol: r.protocol, reused: r.connectionReused,
        id: r.connectionId, origin: t?.requestTime * 1000,
        connect: t?.connectStart, connected: t?.connectEnd,
        send: t?.sendStart, sent: t?.sendEnd, headers: t?.receiveHeadersStart
      });
      pending.delete(p.requestId);
    }
    return obj;
  };
  process.on("exit", () => fs.writeFileSync(process.env.LAB36_NET,
    JSON.stringify(rows), {flag: "wx"}));
}
