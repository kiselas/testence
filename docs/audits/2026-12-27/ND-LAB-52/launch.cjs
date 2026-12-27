// Reuse the basename-only observer from ND-LAB-51. No driver protocol tracing.
if (process.argv.includes("run-driver") && process.env.LAB52_DIR) {
    const worker = process.env.PYTEST_XDIST_WORKER;
    if (!/^gw[0-3]$/.test(worker)) throw Error("unexpected driver owner");
    process.env.LAB44_NODE = require("node:path").join(process.env.LAB52_DIR, worker);
    require("../ND-LAB-51/launch.cjs");
}
