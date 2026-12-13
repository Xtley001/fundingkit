/**
 * fundingkit-mcp: read-only Model Context Protocol tools over fundingkit.
 *
 * Tools: current_rates, funding_history, carry_curve, net_carry, liquidation_distance.
 * Every tool only reads public market data or computes; none signs, places,
 * cancels or transfers anything. There is no order code in this package and it
 * does not depend on fundingkit-exec.
 */
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import { z } from 'zod'
import { createRequire } from 'node:module'
import { adapter as dataAdapter, type Venue } from 'fundingkit-data'
import type { FundingRate, FuturesQuote, CarryPoint, Compounding } from 'fundingkit/schema'

const require = createRequire(import.meta.url)
// The core is a CommonJS package (napi-rs); load it the same way under ESM.
const fk = require('fundingkit') as typeof import('fundingkit')

export interface MarketData {
  currentRates(symbol?: string): Promise<FundingRate[]>
  history(symbol: string, start: number, end: number): Promise<FundingRate[]>
  futures(base?: string): Promise<FuturesQuote[]>
}
export interface ServerOptions {
  /** Market data per venue. Defaults to fundingkit-data's public adapters (network). */
  adapter?: (venue: Venue) => MarketData
}

export const VERSION = '0.0.1'
const VENUES = ['hyperliquid', 'binance', 'bybit', 'okx', 'dydx'] as const
const MAX_HISTORY_MS = 31 * 86_400_000
/** Every tool: reads or computes only. */
export const READ_ONLY = { readOnlyHint: true, destructiveHint: false, idempotentHint: true } as const

const json = (value: unknown) => ({ content: [{ type: 'text' as const, text: JSON.stringify(value) }] })
const failure = (e: unknown) => ({ isError: true, content: [{ type: 'text' as const, text: String((e as Error)?.message ?? e) }] })
function guarded<A>(run: (a: A) => Promise<unknown> | unknown) {
  return async (a: A) => {
    try { return json(await run(a)) } catch (e) { return failure(e) }
  }
}

export function createServer(options: ServerOptions = {}): McpServer {
  const market = options.adapter ?? ((v: Venue) => dataAdapter(v) as MarketData)
  const server = new McpServer({ name: 'fundingkit-mcp', version: VERSION })
  const venue = z.enum(VENUES).describe('Venue id')

  server.registerTool('current_rates', {
    title: 'Current funding rates',
    description: 'Current (predicted) funding rate per perp on a venue, in the fundingkit schema: decimal rate per intervalMs ' +
      '(positive = longs pay shorts), plus the simple annual rate (APR, ACT/365). Read-only public data.',
    inputSchema: { venue, symbol: z.string().optional().describe('Venue-native symbol, e.g. BTCUSDT, BTC, BTC-USDT-SWAP. Omit for all.') },
    annotations: { ...READ_ONLY, openWorldHint: true },
  }, guarded(async ({ venue: v, symbol }: { venue: Venue; symbol?: string }) => {
    const rows = await market(v).currentRates(symbol)
    return rows.map(r => ({ ...r, apr: fk.annualize(new fk.Rate(r.rate, r.intervalMs), 'simple') }))
  }))

  server.registerTool('funding_history', {
    title: 'Funding history',
    description: 'Settled funding rates for one perp in a half-open UTC window [start, end), at most 31 days. Read-only public data.',
    inputSchema: {
      venue, symbol: z.string(),
      start: z.number().int().describe('Window start, UTC ms'), end: z.number().int().describe('Window end (exclusive), UTC ms'),
    },
    annotations: { ...READ_ONLY, openWorldHint: true },
  }, guarded(async ({ venue: v, symbol, start, end }: { venue: Venue; symbol: string; start: number; end: number }) => {
    if (end - start > MAX_HISTORY_MS) throw Error('invalid_argument: window longer than 31 days')
    return market(v).history(symbol, start, end)
  }))

  const compounding = z.enum(['simple', 'compound', 'continuous']).default('simple')
    .describe('Basis of every output rate (ACT/365): simple 1+r·t, compound (1+r)^t, continuous e^(r·t)')
  const rateQuote = z.object({
    source: z.enum(['lending', 'borrow', 'staking']), venue: z.string(), asset: z.string(), rate: z.number(),
    compounding: z.enum(['simple', 'compound', 'continuous']), tenorMs: z.number().int().positive(), timestamp: z.number().int(),
  })
  server.registerTool('carry_curve', {
    title: 'Carry curve',
    description: 'Annual carry rates over tenor for one underlying: dated-futures basis (Binance USD-M/COIN-M quarterlies, OKX futures) ' +
      'as implied rates, the perp funding rate, and any lending/borrow/staking quotes you pass. Sorted by tenor. Read-only.',
    inputSchema: {
      venue: z.enum(['binance', 'okx']), base: z.string().describe('Underlying, e.g. BTC'),
      perpSymbol: z.string().optional().describe('Perp whose funding joins the curve, e.g. BTCUSDT or BTC-USDT-SWAP'),
      compounding, rates: z.array(rateQuote).default([]),
    },
    annotations: { ...READ_ONLY, openWorldHint: true },
  }, guarded(async (a: { venue: 'binance' | 'okx'; base: string; perpSymbol?: string; compounding: Compounding;
    rates: z.infer<typeof rateQuote>[] }) => {
    const data = market(a.venue)
    const futures = await data.futures(a.base)
    const funding = a.perpSymbol ? await data.currentRates(a.perpSymbol) : []
    return fk.carry.curve({ funding, futures, rates: a.rates, compounding: a.compounding }) as CarryPoint[]
  }))

  const interval = z.union([z.string(), z.number()]).describe('Interval like "1h", "8h", "72h" or milliseconds')
  server.registerTool('net_carry', {
    title: 'Net carry and break-even',
    description: 'Carry of holding a cash-and-carry or perp/perp position for `hold` at a constant funding `rate` per `interval`, ' +
      'after a one-off round-trip cost: gross, fees, net, APR and break-even hours. Cost is a decimal of notional, ' +
      'or computed from per-leg maker/taker fees in bps. Pure computation.',
    inputSchema: {
      rate: z.number().describe('Decimal funding rate per interval, e.g. 0.0001'), interval, hold: interval,
      notional: z.number().nonnegative(),
      cost: z.number().optional().describe('Round-trip cost as a decimal of notional, e.g. 0.0023'),
      fees: z.array(z.object({ maker: z.number(), taker: z.number() })).optional()
        .describe('Per-leg fees in bps, used when cost is omitted'),
      makerFraction: z.number().min(0).max(1).default(0),
    },
    annotations: { ...READ_ONLY, openWorldHint: false },
  }, guarded((a: { rate: number; interval: string | number; hold: string | number; notional: number; cost?: number;
    fees?: { maker: number; taker: number }[]; makerFraction: number }) => {
    const cost = a.cost ?? (a.fees ? fk.roundTripCost(a.fees, a.makerFraction) : undefined)
    if (cost === undefined) throw Error('invalid_argument: give cost or fees')
    const rate = new fk.Rate(a.rate, a.interval)
    const c = fk.netCarry(rate, a.hold, cost, a.notional)
    return { cost, gross: c.gross, fees: c.fees, net: c.net, apr: c.apr, breakevenHours: fk.breakevenHours(rate, cost) }
  }))

  server.registerTool('liquidation_distance', {
    title: 'Liquidation distance',
    description: 'Hyperliquid cross-margin liquidation price of a perp position and how far the mark can move against it, ' +
      'as a fraction of the mark. `qty` is signed (negative = short). Give maxLeverage, or the tiered table. Pure computation.',
    inputSchema: {
      mark: z.number().positive(), qty: z.number(), equity: z.number().describe('Account value backing the position, USD'),
      maxLeverage: z.number().int().positive().optional(),
      tiers: z.object({ lowerBounds: z.array(z.number()), maxLeverages: z.array(z.number().int().positive()) }).optional(),
    },
    annotations: { ...READ_ONLY, openWorldHint: false },
  }, guarded((a: { mark: number; qty: number; equity: number; maxLeverage?: number;
    tiers?: { lowerBounds: number[]; maxLeverages: number[] } }) => {
    const tiers = a.tiers ?? (a.maxLeverage ? { lowerBounds: [0], maxLeverages: [a.maxLeverage] } : undefined)
    if (!tiers) throw Error('invalid_argument: give maxLeverage or tiers')
    const table = new fk.HyperliquidMargin(tiers.lowerBounds, tiers.maxLeverages)
    return {
      liquidationPrice: table.liquidationPrice(a.mark, a.qty, a.equity),
      distance: table.liquidationDistance(a.mark, a.qty, a.equity),
      maintenance: table.maintenance(Math.abs(a.qty * a.mark)),
    }
  }))

  return server
}
