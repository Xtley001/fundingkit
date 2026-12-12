const { test } = require('node:test');
const assert = require('node:assert/strict');
const c = require('../../../fixtures/golden/stats/hyperliquid.json');
const rows = require('../../../' + c.source);
module.exports = function stats(lib) {
  test('recorded hourly statistics', () => {
    const rates = rows.slice(0,c.count).map(r => new lib.Rate(+r.fundingRate, '1h'));
    const threshold = new lib.Rate(+c.threshold, '1h');
    const avg = lib.ema(rates, c.span);
    assert.ok(Math.abs(avg.value - c.ema) <= 1e-18);
    assert.equal(lib.persistence(rates,threshold),c.persistence);
    assert.deepEqual(lib.regime(rates.at(-1), new lib.Rate(+c.previous,'1h')),c.regime);
    assert.ok(Math.abs(lib.drawdown(c.equity.map(Number))-c.drawdown) <= 1e-15);
    assert.ok(Math.abs(lib.sharpe(rates)-c.sharpe) <= 1e-12);
    assert.throws(() => lib.ema([new lib.Rate(0.1, '365d')], 3));
  });
};
