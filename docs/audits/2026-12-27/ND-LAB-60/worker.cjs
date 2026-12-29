if (process.argv.includes("run-driver") && process.env.LAB44_NODE) {
  process.env.LAB60_NET = process.env.LAB44_NODE + ".net";
  require("./phases.cjs");
}
