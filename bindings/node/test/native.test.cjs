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
require("./carry.cjs")(require(".."));
require("node:test").test("carry wrapper module is public", () => {
  const fk = require("..");
  const assert = require("node:assert/strict");
  assert.equal(fk.carry, require("../carry.cjs"));
  assert.ok(Math.abs(fk.carry.impliedRate(100, 101, 91 * 86400000, "simple") - 0.04010989010989011) < 1e-16);
});
