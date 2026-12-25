// Local Playwright Python 1.62 driver only. Do not retain wire data or paths.
import cp from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const out = process.env.S8299_REPORT;
const control = process.env.S8299_DELAY;
if (!out || process.argv[2] !== "run-driver" || !["none", "dispatch", "profile"].includes(control))
  throw Error("Unexpected Playwright driver");
const events = [];
const channels = process.env.S8301_CHANNELS === "1" ? await import("./close_channels.mjs") : null;
const streams = [];
const launches = [];
const start = process.hrtime.bigint();
const now = () => Number(process.hrtime.bigint() - start);
const mark = (name) => events.push([name, now()]);
const spawn = cp.spawn;
cp.spawn = function (file, args, ...rest) {
  const child = spawn.call(this, file, args, ...rest);
  if (!args?.includes("--remote-debugging-pipe")) return child;
  mark("spawn");
  if (process.env.S8305_ARM) {
    const executable = path.basename(child.spawnfile).toLowerCase();
    const allowed = ["chrome.exe", "chrome-headless-shell.exe", "headless_shell.exe"];
    launches.push({
      executable: allowed.includes(executable) ? executable : "unknown",
      ports: args.filter(a => a.startsWith("--remote-debugging-port=")).length
    });
  }
  if (channels) streams.push(channels.monitor(child, now));
  child.once("exit", (code, signal) =>
    mark(code === 0 && signal === null ? "exit" : "abnormal"));
  child.once("close", () => mark("close"));
  const pipe = child.stdio[3];
  const write = pipe.write;
  pipe.write = function (chunk, ...options) {
    if (chunk === '{"method":"Browser.close","id":-9999,"params":{}}') {
      mark("request");
      if (control === "dispatch")
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 400);
      mark("dispatch");
    }
    return write.call(this, chunk, ...options);
  };
  return child;
};

const rm = fs.promises.rm;
fs.promises.rm = async function (dir, ...args) {
  const name = typeof dir === "string" ? path.basename(dir) : "";
  const kind = name.startsWith("playwright_chromiumdev_profile-") ? "profile" :
    name.startsWith("playwright-artifacts-") ? "artifacts" : null;
  if (!kind || !args[0]?.recursive || !args[0]?.force) return rm.call(this, dir, ...args);
  mark(kind);
  if (control === "profile" && kind === control) await sleep(400);
  const result = await rm.call(this, dir, ...args);
  mark(kind + ".removed");
  return result;
};
process.once("exit", (code) => {
  mark(code === 0 ? "driver" : "driver.error");
  fs.writeFileSync(out, JSON.stringify(events), { flag: "wx" });
  if (process.env.S8305_ARM)
    fs.writeFileSync(path.join(path.dirname(out), "launches.json"), JSON.stringify(launches), { flag: "wx" });
  if (channels)
    fs.writeFileSync(path.join(path.dirname(out), "channels.json"), JSON.stringify(streams), { flag: "wx" });
});
