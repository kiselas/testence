// The same monotonic Node clock as meter.cjs. No per-request messages.
if (process.argv.includes("run-driver") && process.env.LAB57_DRIVER) {
  const { performance } = require("node:perf_hooks");
  const fs = require("node:fs");
  const ticks = [performance.now()];
  setInterval(() => ticks.push(performance.now()), 8).unref();
  process.on("exit", () => {
    ticks.push(performance.now());
    fs.writeFileSync(process.env.LAB57_DRIVER, JSON.stringify(ticks), {flag: "wx"});
  });
}
