const assert = require('node:assert/strict');
const fs = require('node:fs');
const { test } = require('node:test');
const month = require('../../../fixtures/raw/binance/2026-11/BTCUSDT-replay.json');
const directory = require('node:path').resolve(__dirname,'../../../fixtures/golden/backtest');
module.exports = function replay(lib) {
  test('November cash-and-carry ledger matches canonical bytes and audited totals', () => {
    const bytes = lib.backtestJson(JSON.stringify(month));
    assert.equal(bytes, fs.readFileSync(directory + '/canonical.json','utf8').trimEnd());
    const ledger = JSON.parse(bytes);
    const expected = require(directory + '/november.json');
    const [p] = ledger.positions;
    assert.equal(ledger.positions.length, 1);
    for (const k of ['funding','basis','fees','net'])
      assert.equal(p[k].toFixed(6), Number(expected[k]).toFixed(6));
    assert.equal(ledger.equityCurve.length,90);
    ledger.equityCurve.forEach((row,i) => {
      assert.equal(row.timestamp,month.rows[i].timestamp);
      assert.equal(row.equity.toFixed(6), Number(expected.firstFourEquity[Math.min(i,3)]).toFixed(6));
    });
  });
};
