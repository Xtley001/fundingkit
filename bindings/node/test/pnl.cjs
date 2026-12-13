const assert = require('node:assert/strict');
const { test } = require('node:test');
const fc = require('fast-check');
const month = require('../../../fixtures/raw/binance/2026-11/BTCUSDT-replay.json');

// Shared by the Node addon and the WASM build: both expose pnlJson(fn, json).
module.exports = function pnl(lib) {
  const call = (fn, input) => JSON.parse(lib.pnlJson(fn, JSON.stringify(input)));
  const sumParts = (a) => a.funding + a.fees + a.basis + a.pricePerp + a.priceHedge + a.slippage;
  const worked = {
    perp: { quantity: -1.5, entryPrice: 100.75, exitPrice: 110.25, entryReference: 101, exitReference: 110 },
    hedge: { quantity: 2, entryPrice: 100.5, exitPrice: 109.5, entryReference: 100, exitReference: 110 },
    funding: 3, fees: 1.25,
  };

  test('pnl: hand-worked attribution', () => {
    assert.deepEqual(call('attribute', worked),
      { funding: 3, fees: -1.25, basis: 1.5, pricePerp: 0, priceHedge: 5, slippage: -2.75, total: 5.5 });
  });

  test('pnl: November ledger re-attributes to its recorded totals', () => {
    const ledger = JSON.parse(lib.backtestJson(JSON.stringify(month)));
    const out = call('attribute_ledger', ledger);
    const [p] = ledger.positions;
    for (const a of [out.positions[0], out.total]) {
      assert.equal(a.funding, p.funding);
      assert.equal(a.fees, p.fees);
      assert.equal(a.basis, p.basis);
      assert.equal(a.total, p.net);
    }
  });

  test('pnl: parts sum bit-for-bit to the total on random positions', () => {
    const price = fc.double({ min: 0.01, max: 1e5, noNaN: true });
    const leg = fc.record({
      quantity: fc.double({ min: -1e3, max: 1e3, noNaN: true }),
      entryPrice: price, exitPrice: price, entryReference: price, exitReference: price,
    });
    fc.assert(fc.property(leg, leg, fc.double({ min: -1e4, max: 1e4, noNaN: true }),
      fc.double({ min: -10, max: 1e3, noNaN: true }), (perp, hedge, funding, fees) => {
        const a = call('attribute', { perp, hedge, funding, fees });
        assert.ok(Object.is(sumParts(a), a.total));
      }), { numRuns: 1000 });
  });

  test('pnl: equity curve and metrics', () => {
    const curve = call('equity_curve', { initial: 100, start: 0, flows: [{ timestamp: 0, amount: 10 }, { timestamp: 5, amount: -5 }] });
    assert.deepEqual(curve, [{ timestamp: 0, equity: 110 }, { timestamp: 5, equity: 105 }]);
    const m = call('metrics', { curve: [{ timestamp: 0, equity: 100 }, { timestamp: 1, equity: 120 }, { timestamp: 2, equity: 90 }], periodsPerYear: 365 });
    assert.equal(m.maxDrawdown, 0.25);
    assert.equal(typeof m.sharpe, 'number');
    assert.equal(typeof m.cagr, 'number');
    assert.throws(() => lib.pnlJson('attribute', JSON.stringify({ ...worked, fees: null })), /^Error: invalid_argument|invalid_argument/);
    assert.throws(() => lib.pnlJson('nope', '{}'), /invalid_argument/);
  });
};
