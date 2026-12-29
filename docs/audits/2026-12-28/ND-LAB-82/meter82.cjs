// Log categories, protocol IDs and a context number only, never expressions.
if (process.argv.includes("run-driver") && process.env.LAB44_NODE) {
  require(process.env.ORIGINAL_METER);
  const { writeFileSync } = require("node:fs");
  const stringify = JSON.stringify, calls = [];
  JSON.stringify = function(obj, ...args) {
    if (Number.isInteger(obj?.id) && obj.method === "Runtime.evaluate") {
      const code = obj.params.expression;
      const kind = code.includes("return new (module.exports.InjectedScript())(") ? "selector"
        : code.includes("return new (module.exports.UtilityScript())(") ? "utility" : "other";
      calls.push([obj.id, obj.params.contextId, kind]);
    }
    return stringify.call(this, obj, ...args);
  };
  process.on("exit", () => writeFileSync(process.env.LAB44_NODE + ".eval",
    stringify(calls), {flag: "wx"}));
}
