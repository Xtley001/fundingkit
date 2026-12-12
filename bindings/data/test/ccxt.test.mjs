import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fromCcxt } from "../dist/index.js";

for (const id of ["binance", "bybit", "okx"])
  test("ccxt " + id, async () => {
    const { market, current, history, bulk } = JSON.parse(
      readFileSync(
        new URL("../../../fixtures/ccxt/" + id + ".json", import.meta.url),
      ),
    );
    const exchange = {
      id,
      market: () => market,
      fetchFundingRates: async () => bulk,
      fetchFundingRate: async () => current,
      fetchFundingRateHistory: async (s, since, limit) =>
        since == null
          ? history.slice(-limit)
          : history.filter((x) => x.timestamp >= since).slice(0, limit),
    };
    const bridge = fromCcxt(exchange);
    for (const [rows, expected] of [
      [await bridge.currentRates(), bulk[market.symbol]],
      [await bridge.currentRates(market.symbol), current],
    ]) {
      assert.deepEqual(
        rows.map((x) => [x.symbol, x.rate, x.intervalMs]),
        [[market.id, expected.fundingRate, 28800000]],
      );
    }
    const rows = await bridge.history(
      market.symbol,
      history[1].timestamp,
      history.at(-1).timestamp,
    );
    assert.deepEqual(
      rows.map((x) => [x.timestamp, x.rate]),
      history.slice(1, -1).map((x) => [x.timestamp, x.fundingRate]),
    );
  });
