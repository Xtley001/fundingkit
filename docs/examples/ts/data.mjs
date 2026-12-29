import { readFileSync } from 'node:fs'
import { adapter, KEEPALIVE } from 'fundingkit-data'

// A recorded Hyperliquid response stands in for the network.
// Drop `request` to call the venue's public API.
const tape = JSON.parse(readFileSync('fixtures/data/hyperliquid.json', 'utf8'))
const request = async (path, body) => { console.log('request', path, body.type, body.coin); return tape.history }

const hl = adapter('hyperliquid', { request })
const rows = await hl.history('BTC', tape.start, tape.end)
console.log(rows.length, rows[0])

// Which venues need an application-level ping to keep a stream open:
console.log(Object.keys(KEEPALIVE).sort())
