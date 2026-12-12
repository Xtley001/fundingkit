import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { adapter } from '../dist/index.js'

export const symbols = {binance:'BTCUSDT', hyperliquid:'BTC', bybit:'BTCUSDT', okx:'BTC-USDT-SWAP', dydx:'BTC-USD'}
export const read = name => readFileSync(new URL('../../../fixtures/data/' + name, import.meta.url))
export async function replay(venue) {
  const symbol = symbols[venue]
  const history = JSON.parse(read(venue + '.json'))
  const current = JSON.parse(gunzipSync(read(venue + '-current.json.gz')))
  const stream = JSON.parse(read(venue + '-ws.json'))
  let now = current.time
  async function request(path, body, params = {}) {
    const call = [...current.calls, history].find(c => c.path === path && c.body?.type === body?.type)
    assert.ok(call, path)
    assert.deepEqual(body ?? null, call.body)
    // dYdX accepts both UTC suffixes for the same ISO instant.
    if (params.effectiveBeforeOrAt) params.effectiveBeforeOrAt = params.effectiveBeforeOrAt.replace('Z','+00:00')
    assert.deepEqual(params, call.params)
    return call.response ?? call.history
  }
  let attempts=0
  const api = adapter(venue, { request, clock: () => now, async *frames(url,sub) {
    if (++attempts===1) throw Error("exercise reconnect before replay")
    assert.equal(url,stream.url)
    assert.deepEqual(sub ?? null,stream.subscription)
    yield* stream.frames
  } })
  const rates = await api.currentRates(symbol)
  const settled = await api.history(symbol,history.start,history.end)
  now = stream.time
  const frames = []
  for await (const row of api.stream(symbol)) {frames.push(row);break}
  return {current:rates,history:settled,stream:frames}
}

