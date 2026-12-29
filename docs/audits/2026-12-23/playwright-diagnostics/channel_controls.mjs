// Real exit/close notifications from local short-lived children only.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { compare } from "./channel_compare.mjs";
import { monitor, inspect } from "./close_channels.mjs";

const origin = process.hrtime.bigint();
const now = () => Number(process.hrtime.bigint() - origin);
const source = `
import subprocess,sys
target=sys.argv[1]
if target in ("stdout","stderr","both"):
    subprocess.Popen([sys.executable,"-c","import time; time.sleep(0.65)"],
        stdin=subprocess.DEVNULL,
        stdout=sys.stdout if target in ("stdout","both") else subprocess.DEVNULL,
        stderr=sys.stderr if target in ("stderr","both") else subprocess.DEVNULL)
`;
if (!process.argv[2]) throw Error("Pass the local Python executable");
for (const mode of ["normal", "stdout", "stderr", "both", "block", "normal"]) {
  const child = spawn(process.argv[2], ["-c", source, mode], {
    stdio: ["ignore","pipe","pipe","pipe","pipe"], windowsHide: true
  });
  const row = monitor(child, now);
  if (mode === "block") child.once("exit", () => {
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 500);
  });
  const [code, signal] = await once(child, "close");
  assert.equal(code, 0);
  assert.equal(signal, null);
  const timing = inspect(row);
  console.log(mode, JSON.stringify(timing));
  const expected = { normal: "short", both: "unresolved", block: "clock-gap" };
  assert.equal(timing.signal, expected[mode] ?? mode);
  for (const defect of [
    { streams: row.streams.slice(1) }, { streams: [null, ...row.streams.slice(1)] },
    { exit: row.close + 1 }, { maxGap: timing.span + 1 },
    { ticks: -1 }, { streams: [row.close + 1, ...row.streams.slice(1)] },
  ]) assert.throws(() => inspect({...row, ...defect}), /Incomplete channel timing/);
}

// Exact synthetic ordering for the two CDP endpoints and ambiguous observations.
const row = {spawn: 1, exit: 100, close: 500000100, streams: [80,81,82,83], ticks: 20, maxGap: 30000000};
for (const [i, name] of ["stdout", "stderr", "cdpWrite", "cdpRead"].entries()) {
  const streams = [...row.streams];
  streams[i] = row.close - 1;
  assert.equal(inspect({...row, streams}).signal, name);
  assert.equal(inspect({...row, streams, maxGap: 300000000}).signal, "clock-gap");
}
assert.equal(inspect(row).signal, "unresolved");

// Three distinct launches. The owner is the first launch and the last close.
const phases = ["request", "dispatch", "exit", "close", "artifacts", "profile",
  "profile.removed", "artifacts.removed"];
const events = [["spawn",1], ["spawn",2], ["spawn",3]];
const rows = [];
for (const [i, launch] of [3,2,1].entries()) {
  const t = 10 + i * 10;
  phases.forEach((name, j) => events.push([name, t + j]));
  rows.unshift({spawn:launch,exit:t+2,close:t+3,streams:[t,t,t,t],ticks:0,maxGap:1});
}
events.push(["driver", 40]);
assert.equal(compare(events, rows, 3).length, 3);
const mutations = [
  [events, rows.slice(1)],
  [events, rows.toReversed()],
  [events, [rows[0], rows[1], rows[1]]],
  [events, [{...rows[2], spawn:1}, rows[1], {...rows[0],spawn:3}]],
  [events.slice(0,-1), rows],
  [events.with(5, ["abnormal",12]), rows],
  [events.with(9, ["artifacts.removed",16]), rows],
  [events.with(12, ["dispatch", 4]), rows],
  [events.with(-1, ["driver.error",40]), rows],
];
for (const [e, r] of mutations) assert.throws(() => compare(e,r,3));
assert.throws(() => compare(events,rows,1));
console.log("rejected", mutations.length + 1, "invalid sequences");
