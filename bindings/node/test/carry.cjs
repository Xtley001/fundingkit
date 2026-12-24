const assert = require('node:assert/strict');
const { test } = require('node:test');

// Shared by the Node addon and the WASM build: both expose carryJson(name, json).
module.exports = function carry(lib) {
  const call = (name, input) => JSON.parse(lib.carryJson(name, JSON.stringify(input)));
  const close = (got, want) => assert.ok(Math.abs(got - want) <= 1e-15 * Math.abs(want), `${got} vs ${want}`);
  const DAY = 86400000;

  test('carry: hand-worked basis to implied rate', () => {
    const r = (compounding) => call('implied_rate', { spot: 100, future: 101, tenorMs: 91 * DAY, compounding }).rate;
    close(r('simple'), 0.04010989010989011);
    close(r('compound'), 0.04071780033298953);
    close(r('continuous'), 0.03991066770776209);
    assert.throws(() => lib.carryJson('implied_rate', JSON.stringify({ spot: 0, future: 1, tenorMs: 1, compounding: 'simple' })), /invalid_argument/);
  });

  test('carry: curve is sorted by tenor and every point is on the requested basis', () => {
    const funding = [{ venue: 'binance', symbol: 'BTCUSDT', base: 'BTC', quote: 'USDT', rate: 0.0001, intervalMs: 8 * 3600000, timestamp: 1 }];
    const q = (days, price) => ({ venue: 'okx', symbol: `BTC-USD-${days}`, base: 'BTC', quote: 'USD', expiry: 1 + days * DAY, price, indexPrice: 100, timestamp: 1, inverse: true });
    const rates = [{ source: 'staking', venue: 'lido', asset: 'ETH', rate: 0.03, compounding: 'compound', tenorMs: DAY, timestamp: 1 }];
    const curve = call('curve', { funding, futures: [q(182, 102), q(91, 101)], rates, compounding: 'continuous' });
    assert.deepEqual(curve.map((p) => p.tenorMs), [8 * 3600000, DAY, 91 * DAY, 182 * DAY]);
    assert.deepEqual(curve.map((p) => p.source), ['funding', 'staking', 'basis', 'basis']);
    assert.ok(curve.every((p) => p.compounding === 'continuous'));
    close(curve[2].rate, 0.03991066770776209);
    close(curve[1].rate, Math.log1p(0.03));
    const back = call('convert_rate', { rate: curve[1].rate, from: 'continuous', to: 'compound', tenorMs: DAY }).rate;
    close(back, 0.03);
  });
};
