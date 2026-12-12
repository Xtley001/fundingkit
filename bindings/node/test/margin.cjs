const assert = require('node:assert/strict');
const { test } = require('node:test');
const cases = require('../../../fixtures/golden/margin/hyperliquid.json');

module.exports = function margin(lib) {
  for (const c of cases) test(c.source, () => {
    const table = new lib.HyperliquidMargin([0], [c.maxLeverage]);
    const args = [+c.mark, +c.qty, +c.equity];
    const price = table.liquidationPrice(...args);
    // Snapshot collateral is quoted to micro-USDC and prices to 10 decimals.
    const resolution = 1e-6 / Math.abs(+c.qty) + 1e-10;
    assert.ok(Math.abs(price - c.liquidation) <= resolution);
    assert.ok(Math.abs(table.liquidationDistance(...args) - c.distance) <= resolution / c.mark);
    for (const [actual, expected] of [
      [table.maintenance(Math.abs(c.qty * c.mark)), c.maintenance],
      [table.requiredPerpEquity(+c.mark, +c.qty, 0.1, 1), c.required],
      [table.transfer(+c.required, +c.equity, 0, +c.equity), c.transfer],
    ]) assert.ok(Math.abs(actual - expected) <= Number.EPSILON * Math.abs(expected));
  });
};
