const fs = require("node:fs");
const [libPath, path] = process.argv.slice(2);
const lib = require(libPath);
const termsFor = c => new lib.FundingTerms(c.interval, +c.interest, +c.floor, +c.cap,
    c.venue === "hyperliquid" ? +c.multiplier : undefined,
    c.venue === "hyperliquid" ? +(c.damper ?? 0.0005) : undefined);
const out = JSON.parse(fs.readFileSync(path, "utf8")).map(c => {
    const venue = lib.venues[c.venue];
    const terms = termsFor(c);
    const rate = c.predict
        ? venue.predictNext(libPath.includes("wasm") ? Float64Array.from(c.samples, Number) : c.samples.map(Number), 0, c.now, terms)
        : venue.fundingRate(+c.samples[0], terms);
    const buf = Buffer.alloc(8);
    buf.writeDoubleBE(rate.value);
    const value = buf.toString("hex") + "/" + rate.intervalMs;
    rate.free?.();
    terms.free?.();
    venue.free?.();
    return value;
});
process.stdout.write(JSON.stringify(out));
