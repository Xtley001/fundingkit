import type { Fees, FundingRate } from './schema.js';
export { backtestJson } from './index.js';
export interface PricePoint {
  timestamp: number;
  spotPrice: number;
  perpMark?: number;
}
export interface Strategy {
  venue: string;
  symbol: string;
  entryPerHour: number;
  exitPerHour: number;
  maxHoldMs: number;
  cooldownMs: number;
  initialEquity: number;
  quantity: number;
  fees: Fees;
  makerFraction: number;
}
export interface ClosedPosition {
  openedAt: number;
  closedAt: number;
  quantity: number;
  entryMark: number;
  entrySpot: number;
  exitMark: number;
  exitSpot: number;
  funding: number;
  fees: number;
  basis: number;
  net: number;
  reason: 'threshold' | 'hold' | 'end';
}
export interface Ledger {
  positions: ClosedPosition[];
  equityCurve: { timestamp: number; equity: number }[];
}
export declare function backtest(rows: readonly FundingRate[], prices: readonly PricePoint[], strategy: Strategy): Ledger;
