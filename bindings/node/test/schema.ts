import type { FundingRate, Fees, CarryPosition } from "fundingkit/schema";
export const rate: FundingRate = { venue: "example", symbol: "BTC", base: "BTC", quote: "USD", rate: 0.001, intervalMs: 3600000, timestamp: 1 };
export const fees: Fees = { source: "tier", makerPerp: 0, takerPerp: 0 };
export const position: CarryPosition = { legs: [], openedAt: 0 };
// @ts-expect-error Rates always carry an interval.
export const missingInterval: FundingRate = { venue: "example", symbol: "BTC", base: "BTC", quote: "USD", rate: 0.001, timestamp: 1 };
