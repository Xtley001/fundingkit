import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

type Venue = { base: string; docs: string; endpoints: Record<string, string> };
const venues: Record<string, Venue> = {
  binance: {base: "https://fapi.binance.com", docs: "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api", endpoints: {
    funding: "/fapi/v1/fundingRate?symbol=BTCUSDT&limit=3",
    prices: "/fapi/v1/premiumIndex?symbol=BTCUSDT",
    premium: "/fapi/v1/premiumIndexKlines?symbol=BTCUSDT&interval=1h&limit=3",
  }},
  bybit: {base: "https://api.bybit.com", docs: "https://bybit-exchange.github.io/docs/v5/market/history-fund-rate", endpoints: {
    funding: "/v5/market/funding/history?category=linear&symbol=BTCUSDT&limit=3",
    prices: "/v5/market/tickers?category=linear&symbol=BTCUSDT",
    premium: "/v5/market/premium-index-price-kline?category=linear&symbol=BTCUSDT&interval=60&limit=3",
    margin: "/v5/market/risk-limit?category=linear&symbol=BTCUSDT",
  }},
  okx: {base: "https://www.okx.com", docs: "https://www.okx.com/docs-v5/en/#public-data-rest-api", endpoints: {
    funding: "/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=3",
    mark: "/api/v5/public/mark-price?instId=BTC-USDT-SWAP&instType=SWAP",
    index: "/api/v5/market/index-tickers?instId=BTC-USDT",
    premium: "/api/v5/public/premium-history?instId=BTC-USDT-SWAP&limit=3",
    margin: "/api/v5/public/position-tiers?instType=SWAP&tdMode=cross&instFamily=BTC-USDT",
  }},
  dydx: {base: "https://indexer.dydx.trade", docs: "https://docs.dydx.xyz/indexer-client/http", endpoints: {
    fees: "https://dydx-ops-rest.kingnodes.com/dydxprotocol/v4/feetiers/perpetual_fee_params",
    funding: "/v4/historicalFunding/BTC-USD?limit=3", market: "/v4/perpetualMarkets?ticker=BTC-USD",
  }},
};
const root = fileURLToPath(new URL("../../fixtures/raw/", import.meta.url));
console.warn("hyperliquid skipped: public info API requires POST; recorder uses GET only.");
await Promise.all(Object.entries(venues).map(async ([venue, config]) => {
  const dir = join(root, venue, new Date().toISOString().slice(0,10));
  await mkdir(dir, {recursive:true});
  const manifest = join(dir, "meta.json");
  const meta: Record<string, {url: string; fetchedAt: string; docs: string; error?: string}> = await readFile(manifest, "utf8")
    .then(JSON.parse, error => {
      if (error.code === "ENOENT") return {};
      throw error;
    });
  for (const [endpoint, path] of Object.entries(config.endpoints)) {
    if (meta[endpoint] && !meta[endpoint].error) continue;
    const url = new URL(path, config.base).href;
    const source = {url, fetchedAt: new Date().toISOString(), docs: venue === "dydx" && endpoint === "fees"
      ? "https://github.com/dydxprotocol/v4-chain/blob/main/proto/dydxprotocol/feetiers/query.proto" : config.docs};
    try {
      const response = await fetch(url, {signal: AbortSignal.timeout(20000)});
      if (!response.ok) throw new Error("HTTP " + response.status);
      const raw = await response.text();
      const body = JSON.parse(raw);
      if (body?.retCode || (body?.code != null && Number(body.code) !== 0)) {
        throw new Error(body.retMsg ?? body.msg ?? "API error");
      }
      await writeFile(join(dir, endpoint + ".json"), raw);
      meta[endpoint] = source;
      console.log(venue, endpoint, Buffer.byteLength(raw), "bytes");
    } catch (error) {
      const reason = error instanceof Error && error.cause instanceof Error
        ? error.message + ': ' + error.cause.message : String(error);
      meta[endpoint] = {...source, error: reason};
      console.warn(venue, endpoint, reason);
    }
  }
  await writeFile(join(dir, "meta.json"), JSON.stringify(meta, null, 2) + "\n");
}));
