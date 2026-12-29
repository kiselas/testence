// Validate interleaved launches, sequential closes, and CDP-only cleanup.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { inspect } from "./close_channels.mjs";

const folder = process.argv[2];
const read = name => JSON.parse(fs.readFileSync(path.join(folder, name), "utf8"));
const events = read("node.json");
const rows = read("channels.json");
assert.equal(rows.length, 14);
assert(events.every(([_, t], i) => Number.isSafeInteger(t) && t > 0 &&
  (!i || t >= events[i-1][1])));
assert.equal(events.at(-1)[0], "driver");
const byExit = [...rows].sort((a,b) => a.exit-b.exit);
assert.equal(byExit.at(-1), rows[0]);
let started = 0, closed = 0, attached = 0;
const signals = [];
for (let i = 0; i < events.length - 1;) {
  const [name, t] = events[i];
  if (name === "spawn") {
    const row = rows[started++];
    assert(t <= row.spawn && row.spawn < events[i+1][1]);
    i++;
  } else if (name === "artifacts") {
    // External Chromium is owned by Python. The driver removes only its own artifacts.
    assert.equal(events[i+1][0], "artifacts.removed");
    assert(t < events[i+1][1]);
    attached++;
    i+=2;
  } else {
    const row = byExit[closed++];
    const sample = inspect(row);
    signals.push(sample.signal);
    const steps = events.slice(i,i+8);
    assert.deepEqual(steps.slice(0,4).map(e => e[0]), ["request","dispatch","exit","close"]);
    assert(row.spawn < t && steps[1][1] < row.exit && row.exit <= steps[2][1]);
    assert(steps[2][1] <= row.close && row.close <= steps[3][1]);
    const cleanup = Object.fromEntries(steps.slice(4));
    for (const dir of ["profile","artifacts"])
      assert(cleanup[dir] < cleanup[dir + ".removed"]);
    i+=8;
  }
}
assert.equal(started, rows.length);
assert.equal(closed, started);
assert.equal(attached, 3);
console.log(path.basename(folder), "pipes", signals.join(","), "attached", attached);
