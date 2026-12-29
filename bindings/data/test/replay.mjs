import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { WebSocketServer } from 'ws'
import { adapter, websocket, KEEPALIVE } from '../dist/index.js'

export const symbols = {binance:'BTCUSDT', hyperliquid:'BTC', bybit:'BTCUSDT', okx:'BTC-USDT-SWAP', dydx:'BTC-USD'}
export const read = name => readFileSync(new URL('../../../fixtures/data/' + name, import.meta.url))

/** A local socket server that sends a recorded session verbatim (bare-text frames as text). */
export async function recordedServer(stream, keepalive) {
  const server = new WebSocketServer({port: 0, host: '127.0.0.1'})
  await new Promise(r => server.once('listening', r))
  server.on('connection', ws => {
    const play = async () => {
      for (const f of stream.frames) await new Promise(r => ws.send(typeof f === 'string' ? f : JSON.stringify(f), r))
      ws.close()
    }
    if (!stream.subscription) return void play()
    let subscribed = false
    ws.on('message', m => {
      if (m.toString() === keepalive?.[0]) return
      assert.ok(!subscribed)
      assert.deepEqual(JSON.parse(m.toString()), stream.subscription)
      subscribed = true
      play()
    })
  })
  return {url: 'ws://127.0.0.1:' + server.address().port, close: () => new Promise(r => server.close(r))}
}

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
  const server = await recordedServer(stream, KEEPALIVE[venue])
  let attempts = 0, drained
  const done = new Promise(r => { drained = r })
  const api = adapter(venue, { request, clock: () => now, frames(url, sub, keepalive) {
    attempts++
    if (attempts === 1) return (async function* () { throw Error('exercise reconnect before replay') })()
    if (attempts === 2) {
      assert.equal(url, stream.url)
      assert.deepEqual(sub ?? null, stream.subscription)
      assert.deepEqual(keepalive, KEEPALIVE[venue])
      return websocket(server.url, sub, keepalive)
    }
    // The recorded session ended and the adapter is reconnecting: every frame was consumed.
    drained()
    return (async function* () { await new Promise(() => {}) })()
  } })
  try {
    const rates = await api.currentRates(symbol)
    const settled = await api.history(symbol, history.start, history.end)
    now = stream.time
    const frames = [], it = api.stream(symbol)[Symbol.asyncIterator]()
    for (;;) {
      const next = await Promise.race([it.next(), done.then(() => null)])
      if (!next) break
      frames.push(next.value)
    }
    return {current: rates, history: settled, stream: frames}
  } finally { await server.close() }
}

/** Dated futures from a recorded cassette (calls matched on path, body and params). */
export async function replayFutures(venue, base) {
  const tape = JSON.parse(gunzipSync(read(venue + '-futures.json.gz')))
  async function request(path, body, params = {}) {
    const call = tape.calls.find(c => c.path === path && JSON.stringify(c.params) === JSON.stringify(params))
    assert.ok(call, path)
    assert.deepEqual(body ?? null, call.body)
    return call.response
  }
  return adapter(venue, {request}).futures(base)
}
