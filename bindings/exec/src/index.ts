/**
 * fundingkit-exec — two-leg execution for funding-rate carry, extracted from
 * Osprey's engine (packages/engine, M2/M3). Opt-in and separate from the
 * fundingkit math on purpose: this package places orders.
 *
 *   ExchangeClient          the venue surface the executor needs
 *   enterPosition / exitPosition / rotate / reconcileHedge / reducePosition
 *   HyperliquidExchange     Hyperliquid implementation (perp + spot hedge)
 *   FillRecorder            wraps any ExchangeClient and records actual fills/fees
 *
 * Test your own strategy against the fake venue: import from
 * 'fundingkit-exec/testing' (FakeHyperliquid, checkInvariants, scenarios).
 * No warranty; testnet first. See LICENSE.
 */
export * from './exec/exchange.js';
export * from './exec/executor.js';
export * from './exec/hyperliquidExchange.js';
export * from './exec/fillRecorder.js';
export * from './api/hyperliquid.js';
export * from './api/marketMetadata.js';
export * from './api/funding.js';
export * from './signing.js';
export type { FundingRate, FundingEvent, Candle, RateHeat } from './types/funding.js';
export { HL_REST_URL, HL_WS_URL, ENABLE_TESTNET } from './utils/constants.js';
