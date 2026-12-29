// Trace only the basename of the browser that was actually started.
if (process.argv.includes("run-driver") && process.env.LAB44_NODE) {
    const cp = require("node:child_process");
    const fs = require("node:fs");
    const path = require("node:path");
    const spawn = cp.spawn;
    cp.spawn = function (file, args, ...rest) {
        const child = spawn.call(this, file, args, ...rest);
        if (args?.includes("--remote-debugging-pipe")) {
            const out = process.env.LAB44_NODE + ".browser";
            child.once("spawn", () => fs.writeFileSync(out, path.basename(file), {flag:"wx"}));
        }
        return child;
    };
}
