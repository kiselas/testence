// Extra measurements in the synthetic driver only. Never record CDP payloads.
if (process.argv.includes("run-driver") && process.env.LAB44_NODE) {
  require(process.env.ORIGINAL_METER);
  const { performance } = require("node:perf_hooks");
  const { writeFileSync } = require("node:fs");
  const ticks = [], probes = [], parse = JSON.parse;
  const now = () => performance.now();
  const interval = setInterval(() => ticks.push(now()), 10);
  interval.unref();
  const pause = new Int32Array(new SharedArrayBuffer(4));
  JSON.parse = function(...args) {
    const obj = parse.apply(this, args);
    if (obj?.method === "getAttribute" && obj.params?.selector?.includes("testence_scan=list")) {
      const start = now();
      if (process.env.LAB77_CONTROL === "node")
        Atomics.wait(pause, 0, 0, 80);
      probes.push([obj.id, start, now()]);
    }
    return obj;
  };
  process.on("exit", () => writeFileSync(process.env.LAB44_NODE + ".ticks",
      JSON.stringify({ ticks, probes }), { flag: "wx" }));
}
