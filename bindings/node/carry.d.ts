import type { CarryPoint, Compounding, FundingRate, FuturesQuote, RateQuote } from './schema.js';
export { carryJson } from './index.js';
/** Annual rate (ACT/365) implied by growth future/spot over tenorMs. */
export declare function impliedRate(spot: number, future: number, tenorMs: number, compounding: Compounding): number;
/** Restate an annual rate on another compounding basis with the same growth over tenorMs. */
export declare function convertRate(rate: number, from: Compounding, to: Compounding, tenorMs: number): number;
export declare function fundingPoint(quote: FundingRate, compounding: Compounding): CarryPoint;
export declare function basisPoint(quote: FuturesQuote, compounding: Compounding): CarryPoint;
export declare function ratePoint(quote: RateQuote, compounding: Compounding): CarryPoint;
/** Points on one basis, sorted by tenor, then source (funding, basis, lending, borrow, staking), venue, symbol. */
export declare function curve(input?: {
  funding?: readonly FundingRate[];
  futures?: readonly FuturesQuote[];
  rates?: readonly RateQuote[];
  compounding?: Compounding;
}): CarryPoint[];
