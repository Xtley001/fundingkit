import { normalize } from "fundingkit";
import type { FundingRate } from "fundingkit/schema";

type Item = Record<string, any>;
interface Exchange {
  id: string;
  market(symbol: string): Item;
  fetchFundingRate(symbol: string): Promise<Item>;
  fetchFundingRates(): Promise<Record<string, Item>>;
  fetchFundingRateHistory(
    symbol: string,
    since?: number,
    limit?: number,
  ): Promise<Item[]>;
}
const spacing = (later: number, earlier: number) =>
  Math.round((later - earlier) / 60000) * 60000;

export function fromCcxt(exchange: Exchange) {
  function record(
    item: Item,
    interval: string | number,
    predicted: boolean,
  ): FundingRate {
    const market = exchange.market(item.symbol),
      rate = normalize(item.fundingRate, "decimal", interval);
    const timestamp =
      item.timestamp ??
      (predicted ? Number(item.info?.ts ?? Date.now()) : undefined);
    if (!Number.isSafeInteger(timestamp))
      throw Error("Missing ccxt funding timestamp");
    const result: FundingRate = {
      venue: exchange.id,
      symbol: market.id,
      base: market.base,
      quote: market.quote,
      rate: rate.value,
      intervalMs: rate.intervalMs,
      timestamp,
      predicted,
    };
    if (predicted && item.fundingTimestamp != null)
      result.nextFundingTime = item.fundingTimestamp;
    for (const field of ["markPrice", "indexPrice", "interestRate"] as const)
      if (item[field] != null) result[field] = item[field];
    return result;
  }

  async function currentRates(symbol?: string) {
    const items = symbol
      ? [await exchange.fetchFundingRate(symbol)]
      : Object.values(await exchange.fetchFundingRates());
    const result = [];
    for (const item of items) {
      let interval = item.interval;
      if (!interval) {
        const latest = await exchange.fetchFundingRateHistory(
          item.symbol,
          undefined,
          2,
        );
        const prior = latest
          .map((x) => x.timestamp)
          .filter((t) => t < item.fundingTimestamp);
        if (!prior.length)
          throw Error("Unknown funding interval for " + item.symbol);
        interval = spacing(item.fundingTimestamp, Math.max(...prior));
      }
      result.push(record(item, interval, true));
    }
    return result;
  }

  async function history(symbol: string, start: number, end: number) {
    if (start >= end) return [];
    const items = new Map<number, Item>();
    let cursor = Math.max(0, start - 2 * 86400000);
    while (cursor < end) {
      const page = await exchange.fetchFundingRateHistory(symbol, cursor, 100);
      if (!page.length) break;
      for (const x of page) items.set(x.timestamp, x);
      const last = Math.max(...page.map((x) => x.timestamp));
      if (last < cursor) throw Error("ccxt funding history cursor stalled");
      cursor = last + 1;
    }
    const result = [];
    let previous: number | undefined;
    for (const [t, x] of [...items].sort(([a], [b]) => a - b)) {
      if (start <= t && t < end) {
        const interval =
          x.interval ?? (previous !== undefined && spacing(t, previous));
        if (!interval)
          throw Error(
            "Missing ccxt funding interval for " + symbol + " at " + t,
          );
        result.push(record(x, interval, false));
      }
      previous = t;
    }
    return result;
  }
  return { currentRates, fundingRates: currentRates, history };
}
