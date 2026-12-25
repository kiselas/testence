// Print only role, signal and numeric durations.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { compare } from "./channel_compare.mjs";

const [mode, ...folders] = process.argv.slice(2);
assert(["single", "presence"].includes(mode) && folders.length > 0);
for (const folder of folders) {
  const read = name => JSON.parse(fs.readFileSync(path.join(folder, name), "utf8"));
  const samples = compare(read("node.json"), read("channels.json"), mode === "single" ? 1 : 3);
  samples.forEach((sample, i) =>
    console.log(path.basename(folder), i === samples.length - 1 ? "owner" : "guest", JSON.stringify(sample)));
}
