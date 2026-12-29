// Live read-only check of one public TS adapter (nightly): current rates, 24h of history and
// one streamed record must parse into the shared schema. Fails loudly on any shape change.
import assert from 'node:assert/strict'
import { adapter } from '../dist/index.js'

const symbols = {hyperliquid: 'BTC', binance: 'BTCUSDT', bybit: 'BTCUSDT', okx: 'BTC-USDT-SWAP', dydx: 'BTC-USD'}
const venue = process.argv[2], symbol = symbols[venue]
assert.ok(symbol, 'usage: live-contract.mjs <' + Object.keys(symbols).join('|') + '>')
const api = adapter(venue), now = Date.now()
const current = await api.currentRates(symbol)
const history = await api.history(symbol, now - 86400000, now)
const it = api.stream(symbol)[Symbol.asyncIterator]()
const timeout = setTimeout(() => { console.error(venue + ': no stream record in 180 s'); process.exit(1) }, 180000)
const {value: frame} = await it.next()
clearTimeout(timeout)
for (const rows of [current, history, [frame]]) {
  assert.ok(rows.length, venue + ': empty result')
  for (const r of rows) {
    assert.equal(r.venue, venue); assert.equal(r.symbol, symbol)
    assert.ok(Number.isFinite(r.rate) && r.intervalMs > 0 && Number.isSafeInteger(r.timestamp), JSON.stringify(r))
  }
}
let futures = []
if (venue === 'binance' || venue === 'okx') {
  futures = await api.futures('BTC')
  assert.ok(futures.length && futures.every(q => q.expiry > q.timestamp && q.price > 0 && q.indexPrice > 0), venue + ': futures')
  assert.deepEqual(new Set(futures.map(q => q.inverse)), new Set([true, false]))
}
console.log(venue, current.length, history.length, frame.timestamp, futures.length)
process.exit(0)
