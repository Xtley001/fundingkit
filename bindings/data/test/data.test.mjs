import { test } from 'node:test'
import assert from 'node:assert/strict'
import { WebSocketServer } from 'ws'
import { normalize, toInterval, Rate } from 'fundingkit'
import { adapter, websocket, KEEPALIVE } from '../dist/index.js'
import { replay, read, symbols } from './replay.mjs'

const HOUR = 3600000
for (const venue of Object.keys(symbols)) test(venue, async () => {
  const result = await replay(venue)
  for (const rows of Object.values(result)) assert.ok(rows.length && rows.every(r => r.symbol === symbols[venue]))
  // Every cassette pins the recorder's settled rows (dataset/<venue>/2026-12.jsonl) for its window.
  const {recorder} = JSON.parse(read(venue + '.json'))
  assert.deepEqual(result.history.map(r => [r.timestamp, r.rate, r.intervalMs]), recorder.map(r => [r.timestamp, r.rate, r.intervalMs]))
  // Unit safety: per-hour value equals the core's for the raw wire string at the documented interval.
  const raw = new Map(settlements(venue))
  const documented = venue === 'hyperliquid' || venue === 'dydx' ? '1h' : '8h'
  const field = {okx: 'realizedRate', dydx: 'rate'}[venue] ?? 'fundingRate'
  for (const r of result.history) {
    const core = toInterval(normalize(Number(raw.get(r.timestamp)[field]), 'decimal', documented), '1h')
    assert.equal(toInterval(new Rate(r.rate, r.intervalMs), '1h').value, core.value)
  }
})

/** Recorded history rows keyed by settlement time, ascending. */
function settlements(venue) {
  const h = JSON.parse(read(venue + '.json')).history
  const rows = Array.isArray(h) ? h : h.result?.list ?? h.data ?? h.historicalFunding
  const key = {hyperliquid: 'time', binance: 'fundingTime', bybit: 'fundingRateTimestamp', okx: 'fundingTime'}[venue]
  return rows.map(x => [venue === 'dydx' ? Date.parse(x.effectiveAt) : Number(x[key]), x]).sort(([a], [b]) => a - b)
}

/** Each venue's cursor rule, as checked against live responses on 2026-12-12 (see test_data.py). */
function server(venue, rows, cap) {
  return async (path, body, q) => {
    if (venue === 'hyperliquid') return rows.filter(([t]) => body.startTime <= t && t <= body.endTime).map(([, x]) => x).slice(0, 500)
    if (venue === 'binance') return rows.filter(([t]) => t <= q.endTime).map(([, x]) => x).slice(-Math.min(cap, q.limit))
    const upto = venue === 'dydx' ? Date.parse(q.effectiveBeforeOrAt) : venue === 'bybit' ? q.endTime : q.after - 1
    const page = rows.filter(([t]) => t <= upto).map(([, x]) => x).reverse().slice(0, Math.min(cap, q.limit))
    return {bybit: {result: {list: page}}, okx: {data: page}, dydx: {historicalFunding: page}}[venue]
  }
}

for (const venue of Object.keys(symbols)) test(venue + ' paginated windows: no gaps, no duplicates, ascending', async () => {
  const rows = settlements(venue), times = rows.map(([t]) => t)
  let seed = 171
  const random = n => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed % n }
  // Window edges on, between and beyond recorded settlements, including before the first one.
  const edge = i => i < 0 ? times[0] - 7 : i >> 1 >= times.length ? times.at(-1) + 7 : times[i >> 1] + (i & 1)
  for (let n = 0; n < 200; n++) {
    const [start, end] = [random(2 * times.length + 4) - 2, random(2 * times.length + 4) - 2].map(edge).sort((a, b) => a - b)
    const got = await adapter(venue, {request: server(venue, rows, 1 + random(7))}).history(symbols[venue], start, end)
    const want = times.flatMap((t, i) => start <= t && t < end ? [i] : [])
    assert.deepEqual(got.map(r => r.timestamp), want.map(i => times[i]))
    for (const [k, r] of got.entries()) {
      const i = want[k]
      const gap = venue === 'hyperliquid' || venue === 'dydx' ? HOUR : i ? times[i] - times[i - 1] : times[1] - times[0]
      assert.equal(r.intervalMs, Math.round(gap / 60000) * 60000)
    }
  }
})

for (const venue of ['okx', 'bybit', 'hyperliquid']) test(venue + ' stream sends its keepalive and skips bare-text frames', async t => {
  // Venues close idle sockets (OKX: code 4004 after 30 s); OKX answers "ping" with a bare "pong".
  const [payload, ms] = KEEPALIVE[venue]
  KEEPALIVE[venue] = [payload, 10]
  t.after(() => { KEEPALIVE[venue] = [payload, ms] })
  const tape = JSON.parse(read(venue + '-ws.json'))
  const data = tape.frames.find(f => typeof f === 'object' && 'data' in f && !['pong', 'subscriptionResponse'].includes(f.channel))
  const wss = new WebSocketServer({port: 0, host: '127.0.0.1'})
  await new Promise(r => wss.once('listening', r))
  t.after(() => new Promise(r => wss.close(r)))
  let pings = 0
  wss.on('connection', ws => ws.on('message', m => {
    if (m.toString() === payload && ++pings === 2) { ws.send('pong'); ws.send(JSON.stringify(data)) }
  }))
  const url = 'ws://127.0.0.1:' + wss.address().port
  const it = adapter(venue, {clock: () => tape.time, frames: (_, sub, keepalive) => websocket(url, sub, keepalive)}).stream(symbols[venue])
  const {value} = await it.next()
  await it.return()
  assert.equal(value.symbol, symbols[venue])
  assert.ok(pings >= 2)
})

for (const status of [403, 451]) test('reports HTTP ' + status + ' without retrying', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(null, {status}))
  await assert.rejects(adapter('bybit').currentRates('BTCUSDT'), {message: 'bybit HTTP ' + status})
  assert.equal(fetch.mock.callCount(), 1)
  const headers = new Headers(fetch.mock.calls[0].arguments[1].headers)
  assert.equal(headers.get('User-Agent'), 'fundingkit/0.1')
})
