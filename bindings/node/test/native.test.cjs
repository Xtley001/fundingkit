require("./suite.cjs")(require(".."));
require("./core_math.cjs")(require(".."));
require("./venues.cjs")(require(".."));
require("./margin.cjs")(require(".."));
require("./stats.cjs")(require(".."));
require("./backtest.cjs")(require(".."));
require("./pnl.cjs")(require(".."));
require("node:test").test("pnl wrapper module is public", () => {
  const fk = require("..");
  const assert = require("node:assert/strict");
  assert.equal(fk.pnl, require("../pnl.cjs"));
  assert.equal(fk.pnl.maxDrawdown([{ timestamp: 0, equity: 100 }, { timestamp: 1, equity: 75 }]), 0.25);
});
