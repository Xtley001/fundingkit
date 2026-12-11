// Replays every recorded venue settlement through the public venue API.
// Shared by the Node addon and the WASM build.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const dir = path.join(__dirname, "../../../fixtures/golden/venues");

module.exports = function venues(lib, { typedSamples = false } = {}) {
  for (const file of fs.readdirSync(dir).filter(f => f.endsWith(".json")).sort()) {
    const cases = JSON.parse(fs.readFileSync(path.join(dir, file), "utf8"));
    test(`venues/${file} (${cases.length} recorded settlements)`, () => {
      for (const c of cases) {
        const hl = c.venue === "hyperliquid";
        const terms = new lib.FundingTerms(c.interval, +c.interest, +c.floor, +c.cap,
          hl ? +c.multiplier : undefined, hl ? +(c.damper ?? 0.0005) : undefined);
        const samples = c.samples.map(Number);
        const rate = c.predict
          ? lib.venues[c.venue].predictNext(typedSamples ? Float64Array.from(samples) : samples, 0, c.now, terms)
          : lib.venues[c.venue].fundingRate(samples[0], terms);
        assert.ok(Math.abs(rate.value - Number(c.expected)) <= Number(c.tolerance), `${c.venue} ${c.settlement}`);
        assert.equal(rate.intervalMs, c.interval);
      }
    });
  }
  test("venue API rejects deployer settings outside Hyperliquid and half-given settings", () => {
    assert.throws(() => lib.venues.binance.fundingRate(0, new lib.FundingTerms("8h", 0.0001, -0.02, 0.02, 1, 0.0005)));
    assert.throws(() => new lib.FundingTerms("1h", 0.0001, -0.005, 0.005, 1, undefined));
  });
};
