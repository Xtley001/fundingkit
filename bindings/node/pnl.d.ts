import type { Ledger } from './backtest.js';
export { pnlJson } from './index.js';
export interface PnlLeg {
  /** Signed base quantity: positive long, negative short. */
  quantity: number;
  entryPrice: number;
  exitPrice: number;
  /** Mark or mid at entry; defaults to `entryPrice`. */
  entryReference?: number;
  /** Mark or mid at exit; defaults to `exitPrice`. */
  exitReference?: number;
}
export interface HedgedPosition {
  perp: PnlLeg;
  hedge: PnlLeg;
  /** Funding received (+) or paid (−), quote currency. */
  funding: number;
  /** Fees paid (+) or net rebate (−), quote currency. */
  fees: number;
}
/** `total` = funding + fees + basis + pricePerp + priceHedge + slippage, summed in that order. */
export interface Attribution {
  funding: number;
  fees: number;
  basis: number;
  pricePerp: number;
  priceHedge: number;
  slippage: number;
  total: number;
}
export interface LedgerAttribution {
  positions: Attribution[];
  total: Attribution;
}
export interface EquityPoint {
  timestamp: number;
  equity: number;
}
export interface Flow {
  timestamp: number;
  amount: number;
}
export interface Metrics {
  /** Sample sd, zero risk-free, × √periodsPerYear; null with < 2 returns or zero variance. */
  sharpe: number | null;
  /** ACT/365; null with no elapsed time. */
  cagr: number | null;
  /** Largest fall from the running equity peak, as a fraction of the peak. */
  maxDrawdown: number;
}
export declare function attribute(position: HedgedPosition): Attribution;
export declare function attributeLedger(ledger: Ledger): LedgerAttribution;
export declare function equityCurve(initial: number, start: number, flows: readonly Flow[]): EquityPoint[];
export declare function metrics(curve: readonly EquityPoint[], periodsPerYear: number): Metrics;
export declare function sharpe(curve: readonly EquityPoint[], periodsPerYear: number): number | null;
export declare function cagr(curve: readonly EquityPoint[]): number | null;
export declare function maxDrawdown(curve: readonly EquityPoint[]): number;
