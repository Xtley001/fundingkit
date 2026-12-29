// fundingkit-mcp: every tool through a real MCP client, market data from recorded cassettes.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { isDeepStrictEqual } from 'node:util'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { adapter } from 'fundingkit-data'
import { createServer } from '../dist/server.js'

const fk = createRequire(import.meta.url)('fundingkit')
const fixture = (name) => readFileSync(new URL('../../../fixtures/data/' + name, import.meta.url))
const gz = (name) => JSON.parse(gunzipSync(fixture(name)))

/** fundingkit-data adapters whose every request is answered from the venue's cassettes. */
function recorded(venue) {
  const current = gz(venue + '-current.json.gz')
  const futures = ['binance', 'okx'].includes(venue) ? [gz(venue + '-futures.json.gz')] : []
  const history = JSON.parse(fixture(venue + '.json'))
  const calls = [...current.calls, ...futures.flatMap(t => t.calls), history]
  const request = async (path, body, params = {}) => {
    const query = { ...params }
    if (query.effectiveBeforeOrAt) query.effectiveBeforeOrAt = query.effectiveBeforeOrAt.replace('Z', '+00:00')
    const call = calls.find(c => c.path === path && isDeepStrictEqual(c.body ?? null, body ?? null) &&
      isDeepStrictEqual(c.params, query))
    if (call) return call.response ?? call.history
    throw Error('unrecorded call ' + path + ' ' + JSON.stringify(params))
  }
  return adapter(venue, { request, clock: () => current.time })
}

async function connect() {
  const server = createServer({ adapter: recorded })
  const client = new Client({ name: 'test', version: '0' })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await Promise.all([server.connect(a), client.connect(b)])
  return client
}
const call = async (client, name, args) => {
  const r = await client.callTool({ name, arguments: args })
  return { error: r.isError === true, value: r.isError ? r.content[0].text : JSON.parse(r.content[0].text) }
}

test('lists exactly the five read-only tools and nothing that trades', async () => {
  const client = await connect()
  const { tools } = await client.listTools()
  assert.deepEqual(tools.map(t => t.name).sort(),
    ['carry_curve', 'current_rates', 'funding_history', 'liquidation_distance', 'net_carry'])
  for (const t of tools) {
    assert.equal(t.annotations.readOnlyHint, true, t.name)
    assert.equal(t.annotations.destructiveHint, false, t.name)
    assert.doesNotMatch(t.name, /order|trade|place|cancel|transfer|withdraw|sign/)
    assert.ok(t.description.length > 40 && t.inputSchema.type === 'object')
  }
  const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url)))
  assert.ok(!('fundingkit-exec' in { ...pkg.dependencies, ...pkg.peerDependencies }))
})

test('current_rates returns the cassette rows plus their APR', async () => {
  const client = await connect()
  for (const [venue, symbol] of [['binance', 'BTCUSDT'], ['okx', 'BTC-USDT-SWAP'], ['hyperliquid', 'BTC']]) {
    const { error, value } = await call(client, 'current_rates', { venue, symbol })
    assert.equal(error, false)
    const direct = await recorded(venue).currentRates(symbol)
    assert.deepEqual(value.map(({ apr, ...row }) => row), direct)
    for (const r of value) assert.equal(r.apr, fk.annualize(new fk.Rate(r.rate, r.intervalMs), 'simple'))
  }
})

test('history replay requires the recorded request window', async () => {
  const tape = JSON.parse(fixture('binance.json'))
  await assert.rejects(recorded('binance').history('BTCUSDT', tape.start, tape.end - 1), /unrecorded call/)
})

test('funding_history returns settled rows and refuses windows over 31 days', async () => {
  const client = await connect()
  const tape = JSON.parse(fixture('binance.json'))
  const { value } = await call(client, 'funding_history', { venue: 'binance', symbol: 'BTCUSDT', start: tape.start, end: tape.end })
  assert.deepEqual(value, await recorded('binance').history('BTCUSDT', tape.start, tape.end))
  assert.ok(value.length > 0 && value.every(r => r.predicted === false))
  const tooLong = await call(client, 'funding_history', { venue: 'binance', symbol: 'BTCUSDT', start: 0, end: 40 * 86_400_000 })
  assert.equal(tooLong.error, true)
})

test('carry_curve matches the core curve built from the same recorded quotes', async () => {
  const client = await connect()
  for (const [venue, perpSymbol] of [['binance', 'BTCUSDT'], ['okx', 'BTC-USDT-SWAP']]) {
    const rates = [{ source: 'staking', venue: 'x', asset: 'BTC', rate: 0.01, compounding: 'compound', tenorMs: 86_400_000, timestamp: 1 }]
    const { error, value } = await call(client, 'carry_curve', { venue, base: 'BTC', perpSymbol, compounding: 'continuous', rates })
    assert.equal(error, false, JSON.stringify(value))
    const data = recorded(venue)
    const expected = fk.carry.curve({ funding: await data.currentRates(perpSymbol), futures: await data.futures('BTC'), rates,
      compounding: 'continuous' })
    assert.deepEqual(value, expected)
    const tenors = value.map(p => p.tenorMs)
    assert.deepEqual(tenors, [...tenors].sort((x, y) => x - y))
    assert.ok(value.some(p => p.source === 'basis') && value.some(p => p.source === 'funding'))
  }
})

test('net_carry equals the core net carry and break-even', async () => {
  const client = await connect()
  const { value } = await call(client, 'net_carry', { rate: 0.0001, interval: '1h', hold: '72h', notional: 10_000, cost: 0.0023 })
  const c = fk.netCarry(new fk.Rate(0.0001, '1h'), '72h', 0.0023, 10_000)
  assert.deepEqual(value, { cost: 0.0023, gross: c.gross, fees: c.fees, net: c.net, apr: c.apr,
    breakevenHours: fk.breakevenHours(new fk.Rate(0.0001, '1h'), 0.0023) })
  const fees = [{ maker: 1.5, taker: 4.5 }, { maker: 4, taker: 7 }]
  const { value: v2 } = await call(client, 'net_carry', { rate: 0.0008, interval: '8h', hold: '30d', notional: 1, fees, makerFraction: 0.5 })
  assert.equal(v2.cost, fk.roundTripCost(fees, 0.5))
  const neither = await call(client, 'net_carry', { rate: 0.0001, interval: '1h', hold: '1h', notional: 1 })
  assert.equal(neither.error, true)
  const bad = await call(client, 'net_carry', { rate: 0.0001, interval: 'soon', hold: '1h', notional: 1, cost: 0 })
  assert.match(bad.value, /invalid_interval/)
})

test('liquidation_distance equals the core Hyperliquid margin table', async () => {
  const client = await connect()
  const args = { mark: 3000, qty: -2, equity: 1500, maxLeverage: 25 }
  const { value } = await call(client, 'liquidation_distance', args)
  const table = new fk.HyperliquidMargin([0], [25])
  assert.deepEqual(value, { liquidationPrice: table.liquidationPrice(3000, -2, 1500),
    distance: table.liquidationDistance(3000, -2, 1500), maintenance: table.maintenance(6000) })
  assert.ok(value.liquidationPrice > 3000 && value.distance > 0)
  assert.equal((await call(client, 'liquidation_distance', { mark: 1, qty: 1, equity: 1 })).error, true)
})

test('stdio: the published CLI answers a real client over a pipe', async () => {
  const transport = new StdioClientTransport({ command: process.execPath,
    args: [fileURLToPath(new URL('../dist/cli.js', import.meta.url))], stderr: 'pipe' })
  const client = new Client({ name: 'stdio-test', version: '0' })
  await client.connect(transport)
  try {
    const { tools } = await client.listTools()
    assert.equal(tools.length, 5)
    const r = await client.callTool({ name: 'net_carry', arguments: { rate: 0.0001, interval: '1h', hold: '72h', notional: 10_000, cost: 0.0023 } })
    assert.ok(Math.abs(JSON.parse(r.content[0].text).net - 49) < 1e-9)
  } finally { await client.close() }
})
