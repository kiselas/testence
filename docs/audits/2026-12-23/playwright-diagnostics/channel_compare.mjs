import assert from "node:assert/strict";
import { inspect } from "./close_channels.mjs";

// A record is usable only with the matching driver's independent event list.
export function compare(events, rows, expected) {
  assert([1, 3].includes(expected));
  assert(Array.isArray(rows) && rows.length === expected);
  assert(Array.isArray(events) && events.length === 9 * expected + 1);
  assert(events.every((e, i) => Array.isArray(e) && e.length === 2 &&
    Number.isSafeInteger(e[1]) && e[1] > 0 && (!i || e[1] >= events[i-1][1])));
  assert.equal(events.at(-1)[0], "driver");
  for (let i = 0; i < expected; i++) {
    assert.equal(events[i][0], "spawn");
    assert(events[i][1] <= rows[i].spawn && rows[i].spawn < events[i+1][1]);
  }
  const closed = [...rows].sort((a,b) => a.exit-b.exit);
  assert.equal(closed.at(-1), rows[0], "Manager must close last");
  return closed.map((row, i) => {
    const sample = inspect(row);
    const start = expected + i*8;
    const steps = events.slice(start, start+8);
    assert.deepEqual(steps.slice(0, 4).map(e => e[0]), ["request", "dispatch", "exit", "close"]);
    assert(steps[1][1] < row.exit && row.exit <= steps[2][1] && steps[2][1] <= row.close);
    assert(row.close <= steps[3][1]);
    const cleanup = Object.fromEntries(steps.slice(4));
    for (const dir of ["profile", "artifacts"]) {
      assert(cleanup[dir] < cleanup[dir + ".removed"]);
    }
    return sample;
  });
}
