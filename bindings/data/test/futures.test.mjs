import assert from 'node:assert/strict'
import { test } from 'node:test'
import { gunzipSync } from 'node:zlib'
import fk from 'fundingkit'
import { adapter } from '../dist/index.js'
import { read, replayFutures } from './replay.mjs'

for (const venue of ['binance', 'okx']) {
  test(`${venue} dated futures replay from the cassette`, async () => {
    const quotes = await replayFutures(venue)
    assert.ok(quotes.length > 0)
    for (const q of quotes) {
      assert.equal(q.venue, venue)
      assert.ok(q.expiry > q.timestamp && q.price > 0 && q.indexPrice > 0)
      assert.deepEqual(Object.keys(q).sort(), ['base','expiry','indexPrice','inverse','price','quote','symbol','timestamp','venue'])
    }
    assert.deepEqual(new Set(quotes.map(q => q.inverse)), new Set([true, false]))
    const btc = await replayFutures(venue, 'BTC')
    assert.ok(btc.length > 0 && btc.length < quotes.length && btc.every(q => q.base === 'BTC'))
  })

  test(`${venue} carry curve from cassettes is sorted by tenor`, async () => {
    const tape = JSON.parse(gunzipSync(read(venue + '-current.json.gz')))
    const request = async (path, body, params = {}) =>
      tape.calls.find(c => c.path === path && JSON.stringify(c.params) === JSON.stringify(params)).response
    const symbol = venue === 'okx' ? 'BTC-USDT-SWAP' : 'BTCUSDT'
    const funding = await adapter(venue, {request, clock: () => tape.time}).currentRates(symbol)
    const futures = await replayFutures(venue, 'BTC')
    const points = fk.carry.curve({funding, futures, compounding: 'compound'})
    assert.equal(points.length, funding.length + futures.length)
    const tenors = points.map(p => p.tenorMs)
    assert.deepEqual(tenors, [...tenors].sort((a, b) => a - b))
    assert.equal(points[0].source, 'funding')
  })
}

test('venues without dated futures throw', async () => {
  await assert.rejects(adapter('dydx', {request: async () => ({})}).futures(), /no dated futures/)
})
