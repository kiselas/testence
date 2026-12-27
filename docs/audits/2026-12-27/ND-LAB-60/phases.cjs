// Observe only the synthetic main document on the local driver. No payloads or URLs.
if (process.argv.includes("run-driver") && process.env.LAB60_NET) {
  const fs = require("node:fs");
  const { performance } = require("node:perf_hooks");
  const parse = JSON.parse, rows = [], pending = new Map(), loaders = new Map();
  JSON.parse = function(...args) {
    const obj = parse.apply(this, args);
    const p = obj?.params;
    if (!p) return obj;
    if (obj.method === "Network.requestWillBeSent" && p.type === "Document") {
      const match = /^http:\/\/127\.0\.0\.1:\d+\/(form|(?:3|1000)\.html\?i=\d+)$/.exec(p.request.url);
      if (!match || p.request.method !== "GET") throw Error("unexpected document");
      const row = {path: "/" + match[1], start: p.timestamp*1000, request: performance.now()};
      rows.push(row);
      pending.set(p.requestId, row);
      loaders.set(p.loaderId, row);
    } else if (obj.method === "Network.responseReceived" && pending.has(p.requestId)) {
      const r = p.response, t = r.timing;
      Object.assign(pending.get(p.requestId), {
        response: p.timestamp*1000, reported: performance.now(), status: r.status,
        id: Number(r.headers["X-Lab-Id"]), protocol: r.protocol, cached: !!(r.fromDiskCache || r.fromServiceWorker || r.fromPrefetchCache),
        origin: t.requestTime*1000, sent: t.sendEnd, send: t.sendStart,
        headers: t.receiveHeadersStart, headersEnd: t.receiveHeadersEnd
      });
    } else if (obj.method === "Network.loadingFinished" && pending.has(p.requestId)) {
      Object.assign(pending.get(p.requestId), {finished:p.timestamp*1000, bytes:p.encodedDataLength});
      pending.delete(p.requestId);
    } else if (obj.method === "Page.lifecycleEvent" && loaders.has(p.loaderId) &&
               ["DOMContentLoaded", "load"].includes(p.name)) {
      const row = loaders.get(p.loaderId);
      if (p.name in row) throw Error("duplicate lifecycle event");
      row[p.name] = p.timestamp*1000;
      row[p.name + "Seen"] = performance.now();
    }
    return obj;
  };
  process.on("exit", () => fs.writeFileSync(process.env.LAB60_NET, JSON.stringify(rows),{flag:"wx"}));
}
