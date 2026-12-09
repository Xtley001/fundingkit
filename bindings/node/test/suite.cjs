const assert = require("node:assert/strict");
const test = require("node:test");
const fc = require("fast-check");
const golden = require("../../../fixtures/golden/to_interval.json");

module.exports = function suite({ Rate, toInterval }) {
  for (const {id, rate, target, expect} of golden.cases) {
    test(id, () => {
      const run = () => toInterval(new Rate(Number(rate.value), rate.interval), target);
      if (expect.error) {
        assert.throws(run, {message: new RegExp("^" + expect.error + ": ")});
      } else {
        const result = run();
        assert.equal(result.intervalMs, expect.intervalMs);
        const want = Number(expect.value);
        assert.ok(Math.abs(result.value - want) <= Math.abs(want) * golden.tolerance.relative);
      }
    });
  }
  test("unsupported intervals report the stable error code", () => {
    for (const interval of [true, null, {}, 1n]) {
      assert.throws(() => new Rate(1, interval), {message: /^invalid_interval: /});
    }
  });
  test("integer interval multiples scale exactly in each direction", () => {
    fc.assert(fc.property(fc.double({min:-1e100, max:1e100, noNaN:true}), fc.integer({min:1,max:1e6}),
      fc.integer({min:1,max:1000}), (value, source, factor) => {
        const original = new Rate(value, source);
        const scaled = toInterval(original, source * factor);
        assert.equal(scaled.intervalMs, source * factor);
        assert.equal(scaled.value, value * factor);
        assert.equal(toInterval(scaled, source).value, (value * factor) / factor);
        assert.equal(toInterval(original, source).value, value);
      }), {numRuns:2000});
  });
};
