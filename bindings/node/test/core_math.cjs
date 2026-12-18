// L2 golden fixtures through a JS build (shared by the Node and WASM suites).
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const dispatch = require("../../../tools/parity/js_dispatch.cjs");

const dir = path.join(__dirname, "../../../fixtures/golden");

module.exports = function coreMath(lib) {
  const run = dispatch(lib);
  for (const file of fs.readdirSync(dir).filter(f => f.endsWith(".json")).sort()) {
    const doc = JSON.parse(fs.readFileSync(path.join(dir, file), "utf8"));
    if (doc.function === "to_interval") continue;
    for (const c of doc.cases) {
      test(`${doc.function}/${c.id}`, () => {
        const got = run(doc.function, c.args);
        if (c.expect.error) return assert.deepEqual(got, { error: c.expect.error });
        assert.deepEqual(Object.keys(got).sort(), Object.keys(c.expect).sort());
        for (const [field, want] of Object.entries(c.expect)) {
          if (want === null || typeof want === "number" || String(want).startsWith("str:")) assert.equal(got[field], want, field);
          else {
            const g = Number(got[field]), w = Number(want);
            assert.ok(g === w || Math.abs(g - w) <= Math.abs(w) * doc.tolerance.relative, `${field}: ${g} vs ${w}`);
          }
        }
      });
    }
  }
  test("history accepts Rate instances and plain objects alike", () => {
    const a = lib.annualizeHistory([new lib.Rate(0.0001, "1h"), { value: 0.0008, interval: "8h" }], "simple");
    assert.ok(Math.abs(a - 0.876) < 1e-12);
  });
  test("walkBook rejects malformed levels with a stable code", () => {
    assert.throws(() => lib.walkBook([[100]], "buy", 1), { message: /^invalid_argument: / });
  });
};
